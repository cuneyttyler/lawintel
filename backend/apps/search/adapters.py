"""Source adapter interface + real implementations (technical.md §3/§7).

Each adapter talks DIRECTLY to the official government site's own underlying
JSON API — reverse-engineered from each site's own client-side JS, not via
any third-party wrapper. Endpoints found and verified 2026-07:

- Yargıtay  (karararama.yargitay.gov.tr): POST /aramalist, GET /getDokuman?id=
- Danıştay  (karararama.danistay.gov.tr): POST /aramalist (andKelimeler[]),
  GET /getDokuman?id=&arananKelime= (full text embedded HTML-escaped in the
  page shell, not clean JSON like Yargıtay — same "tr.gov.adalet.core" backend
  framework, different frontend quirk)
- mevzuat.gov.tr: POST /anasayfa/MevzuatDatatable (search text is base64),
  GET /anasayfa/MevzuatFihristDetayIframe?... for full text
- AYM (kararlarbilgibankasi.anayasa.gov.tr): POST /api/core/public/search —
  structured/paginated listing works and returns a real summary field
  (kararKonusu) per decision, but the server-side free-text keyword field
  was NOT identified after reasonable effort (React SPA, minified bundle,
  backend silently ignores unrecognized fields rather than erroring like the
  other two sites did). AymAdapter therefore filters client-side over a
  bounded window of recent decisions — real government data, but recall is
  limited to that window, not the full ~25k-decision archive. Revisit if the
  real field name surfaces (e.g. by inspecting real browser devtools traffic,
  which this environment can't do).

On-demand calls (live_search, fetch_document) have a short timeout and fail
quietly to an empty result. The crawler's listing calls (list_page) raise
SourceUnavailable instead, and apps.ingestion.crawler does the retrying,
backoff and pausing.
"""

import abc
import base64
import html as html_lib
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime

import httpx

from .text import extract_keywords, keyword_score

_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'
)
_TIMEOUT = 8.0
# Listing requests made by the crawler: no user is waiting, and a day's
# listing at page size 100 is a bigger response than a live-search page.
_CRAWL_TIMEOUT = 30.0

# Politeness delay between paginated requests during bulk_crawl only —
# on-demand live_search/fetch_document stay a single call each and don't
# need this. bulk_crawl issues many requests in a row against a real
# government site with no documented rate limit, so this is a deliberate
# throttle rather than a performance concern (product.md §14.1).
_CRAWL_DELAY = 0.4


@dataclass
class RawDocument:
    external_id: str
    url: str
    title: str
    full_text: str
    doc_type: str
    court_chamber: str = ''
    decision_date: date | None = None
    esas_no: str = ''
    karar_no: str = ''
    norm_type: str = ''
    # 'KESİNLEŞTİ' / 'KESİNLEŞMEDİ' where the source reports it (UYAP Emsal).
    finality: str = ''
    # Structured facts the source's API states outright (AYM's outcome,
    # Official Gazette publication), kept in Document.facts['source'].
    extra: dict = field(default_factory=dict)


@dataclass
class LiveResult:
    external_id: str
    url: str
    title: str
    snippet: str
    provenance: str = 'live_only'
    metadata: dict = field(default_factory=dict)
    # Set when the listing itself already carries the whole document (AYM),
    # so the crawler has nothing further to fetch for this row.
    document: 'RawDocument | None' = None


class SourceUnavailable(Exception):
    """A request failed in a way that says nothing about the document
    (timeout, refused connection, server error, unparseable body).
    Distinct from "the page is empty" or "this document cannot be read":
    the crawler stops the page and retries it later, where an empty page
    just ends the unit."""


class RateLimited(SourceUnavailable):
    """The site answered 429: we are asking too often. `retry_after` is
    the wait it asked for, in seconds, when it said."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def _raise_for_refusal(url: str, resp: httpx.Response) -> None:
    if resp.status_code == 429:
        header = resp.headers.get('Retry-After', '')
        raise RateLimited(f'{url}: 429 Too Many Requests', float(header) if header.isdigit() else None)
    if resp.status_code >= 500:
        raise SourceUnavailable(f'{url}: HTTP {resp.status_code}')


_clients: dict = {}


def _client() -> httpx.Client:
    """One client per process, kept: it holds the cookies the sites' web
    firewall sets, as a browser would, instead of arriving as a new
    stranger on every request, and it reuses connections."""
    import os

    pid = os.getpid()   # a forked worker must not share its parent's sockets
    if pid not in _clients:
        _clients.clear()
        _clients[pid] = httpx.Client(timeout=_CRAWL_TIMEOUT, follow_redirects=False)
    return _clients[pid]


@dataclass(frozen=True)
class CrawlUnit:
    """One independently-pageable slice of a source, chosen so a crawl can
    stop after any page and pick up again:

    - `keyword`: results for one search term (every keyword-capable source)
    - `day`: every decision dated `value` (ISO date) — full coverage, no
      keyword needed, for the sources with a detailed-search endpoint
    - `norm_type`: every piece of legislation of one mevzuat.gov.tr type
    - `all`: the source's whole listing (AYM)
    """

    kind: str
    value: str = ''


@dataclass
class ListPage:
    stubs: list[LiveResult]
    has_more: bool


def _has_more(rows: list, page: int, page_size: int, total) -> bool:
    if not rows:
        return False
    if isinstance(total, int):
        return (page + 1) * page_size < total
    return len(rows) >= page_size


class BaseSourceAdapter(abc.ABC):
    # Sites behind the same infrastructure see us as one client and limit
    # us as one: their requests share a pace (apps.ingestion.crawler._pace).
    # Defaults to the source's own key.
    pace_group: str | None = None

    """One implementation per Source (e.g. YargitayAdapter, MevzuatAdapter)."""

    source_key: str
    # Which CrawlUnit kinds list_page accepts.
    crawl_unit_kinds: tuple[str, ...] = ()

    def list_page(self, unit: CrawlUnit, page: int, page_size: int) -> ListPage:
        """One page (0-based) of one unit's listing, as stubs to fetch.
        Raises SourceUnavailable when the site could not be read."""
        raise NotImplementedError

    def bulk_crawl(
        self, keyword: str | None = None, *, max_pages: int = 5, page_size: int = 20,
    ) -> Iterator[RawDocument]:
        """Yield fully-fetched RawDocuments for one keyword's pages (or, for
        a source that needs no keyword, its whole listing). A convenience
        loop over list_page for scripts and tests; the real crawler
        (apps.ingestion.crawler) drives list_page itself, one page per task,
        so it can pause, resume and skip documents it already has."""
        if keyword and 'keyword' in self.crawl_unit_kinds:
            unit = CrawlUnit('keyword', keyword)
        elif 'all' in self.crawl_unit_kinds:
            unit = CrawlUnit('all')
        else:
            return
        for page in range(max_pages):
            try:
                listing = self.list_page(unit, page, page_size)
            except SourceUnavailable:
                return
            for stub in listing.stubs:
                doc = stub.document or self.fetch_document(stub.external_id, metadata=stub.metadata)
                if doc is not None:
                    if not doc.title:
                        doc.title = stub.title
                    yield doc
                if stub.document is None:
                    time.sleep(_CRAWL_DELAY)
            if not listing.has_more:
                return
            time.sleep(_CRAWL_DELAY)

    @abc.abstractmethod
    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        """Fetch full text for one result found via live_search. kwargs may
        carry the LiveResult.metadata dict (some sources need it, e.g.
        Danıştay's getDokuman requires the original search term again)."""
        raise NotImplementedError

    @abc.abstractmethod
    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        """Query the source's own live search endpoint at answer/search time."""
        raise NotImplementedError


# --- shared helpers -----------------------------------------------------

_TAG_RE = re.compile(r'<[^>]+>')
_BR_RE = re.compile(r'<br\s*/?>', re.IGNORECASE)
_STYLE_SCRIPT_RE = re.compile(r'<(style|script|xml)\b[^>]*>.*?</\1>', re.IGNORECASE | re.DOTALL)
# HTML comments, which is also where Word hides its settings
# ("<!--[if gte mso 9]><xml>...</xml><![endif]-->").
_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)


def _strip_html(raw: str) -> str:
    if not raw:
        return ''
    text = _COMMENT_RE.sub('', raw)
    text = _STYLE_SCRIPT_RE.sub('', text)  # drop tag AND its content, not just the tags
    text = _BR_RE.sub('\n', text)
    text = _TAG_RE.sub('', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


_BLOCK_END_RE = re.compile(r'</(p|div|tr|li|h[1-6]|table|blockquote)\s*>', re.IGNORECASE)


def _word_html_to_text(raw: str) -> str:
    """Text of an HTML document saved from Microsoft Word, as AYM's decisions
    are. Word wraps its source lines inside paragraphs, so a raw line break
    is only a space; paragraphs, table rows and <br> are the real breaks."""
    if not raw:
        return ''
    text = re.sub(r'\s+', ' ', _COMMENT_RE.sub('', raw))
    text = _BLOCK_END_RE.sub('\n', text)
    text = _strip_html(text)
    lines = [line.strip() for line in text.split('\n')]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def _parse_tr_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, '%d.%m.%Y').date()
    except ValueError:
        return None


def _post_json(url: str, body: dict, *, extra_headers: dict | None = None) -> dict | None:
    headers = {'User-Agent': _USER_AGENT, 'Content-Type': 'application/json; charset=utf-8'}
    if extra_headers:
        headers.update(extra_headers)
    try:
        resp = _client().post(url, json=body, headers=headers, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _post_json_strict(url: str, body: dict) -> dict:
    """Like _post_json, but a failure raises SourceUnavailable instead of
    looking like an empty answer — the crawler has to tell the two apart."""
    headers = {'User-Agent': _USER_AGENT, 'Content-Type': 'application/json; charset=utf-8'}
    try:
        resp = _client().post(url, json=body, headers=headers, timeout=_CRAWL_TIMEOUT)
    except httpx.HTTPError as exc:
        raise SourceUnavailable(f'{url}: {exc.__class__.__name__}: {exc}') from exc
    _raise_for_refusal(url, resp)
    try:
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise SourceUnavailable(f'{url}: {exc.__class__.__name__}: {exc}') from exc
    if not isinstance(payload, dict):
        raise SourceUnavailable(f'{url}: unexpected response shape')
    return payload


def _day_span(value: str) -> tuple[str, str]:
    """A "day" unit's dates as the sites want them: either one day
    ("2024-03-05") or a span ("2024-03-01..2024-03-07")."""
    start, _, end = value.partition('..')
    return _tr_date(start), _tr_date(end or start)


def _tr_date(iso_date: str) -> str:
    """'2024-03-05' -> '05.03.2024', the format the court sites expect."""
    return datetime.strptime(iso_date, '%Y-%m-%d').strftime('%d.%m.%Y')


def _get(url: str, params: dict | None = None, *, extra_headers: dict | None = None) -> httpx.Response | None:
    """None when this document cannot be had (not found, refused as a bad
    request). Raises SourceUnavailable when the site itself is the problem
    (unreachable, overloaded, rate-limiting us): the crawler must then stop
    and come back, not record the document as unreadable and move on.
    Live search catches both."""
    headers = {'User-Agent': _USER_AGENT}
    if extra_headers:
        headers.update(extra_headers)
    try:
        resp = _client().get(url, params=params, headers=headers, timeout=_TIMEOUT)
    except httpx.HTTPError as exc:
        raise SourceUnavailable(f'{url}: {exc.__class__.__name__}: {exc}') from exc
    _raise_for_refusal(url, resp)
    if resp.status_code >= 400:
        return None
    return resp


# --- Yargıtay -------------------------------------------------------------

# Yargıtay, Danıştay and UYAP Emsal are served from one Ministry of Justice
# network (212.175.130.0/24) behind the same web firewall, which rate-limits
# per client address across all three: paced separately at one request a
# second each, they answered 429 within a minute (2026-10-14).
_ADALET_KARARARAMA = 'adalet-karararama'


class YargitayAdapter(BaseSourceAdapter):
    source_key = 'tr-yargitay'
    pace_group = _ADALET_KARARARAMA
    BASE_URL = 'https://karararama.yargitay.gov.tr'
    crawl_unit_kinds = ('keyword', 'day')
    TITLE_PREFIX = 'Yargıtay'
    CHAMBER_FIELD = 'daire'

    def _stub(self, row: dict, extra: dict | None = None) -> LiveResult | None:
        rid = row.get('id')
        if rid is None:
            return None
        chamber = row.get(self.CHAMBER_FIELD, '')
        metadata = {
            'court_chamber': chamber,
            'esas_no': row.get('esasNo', ''),
            'karar_no': row.get('kararNo', ''),
            'decision_date': _parse_tr_date(row.get('kararTarihi')),
            'finality': row.get('durum', ''),
        }
        metadata.update(extra or {})
        prefix = f'{self.TITLE_PREFIX} ' if self.TITLE_PREFIX else ''
        return LiveResult(
            external_id=str(rid), url=f'{self.BASE_URL}/getDokuman?id={rid}',
            title=f"{prefix}{chamber} E.{row.get('esasNo', '')} K.{row.get('kararNo', '')}",
            snippet='', metadata=metadata,
        )

    def _day_body(self, iso_date: str, page: int, page_size: int) -> dict:
        start, end = _day_span(iso_date)
        return {
            'arananKelime': '', 'esasYil': '', 'esasIlkSiraNo': '', 'esasSonSiraNo': '',
            'kararYil': '', 'kararIlkSiraNo': '', 'kararSonSiraNo': '',
            'baslangicTarihi': start, 'bitisTarihi': end,
            'siralama': '3', 'siralamaDirection': 'desc',
            'birimYrgKurulDaire': '', 'birimYrgHukukDaire': '', 'birimYrgCezaDaire': '',
            'pageSize': page_size, 'pageNumber': page + 1,
        }

    def list_page(self, unit: CrawlUnit, page: int, page_size: int) -> ListPage:
        # Two endpoints, verified 2026-10: /aramalist needs a search term;
        # /aramadetaylist (the site's "detaylı arama") accepts a date range
        # with no term at all, which is what makes a complete, keyword-free
        # crawl possible — one day per unit keeps every listing small.
        if unit.kind == 'keyword':
            payload = _post_json_strict(
                f'{self.BASE_URL}/aramalist',
                {'data': {'arananKelime': unit.value, 'pageSize': page_size, 'pageNumber': page + 1}},
            )
            extra = {'search_query': unit.value}
        elif unit.kind == 'day':
            payload = _post_json_strict(
                f'{self.BASE_URL}/aramadetaylist', {'data': self._day_body(unit.value, page, page_size)},
            )
            extra = {}
        else:
            raise ValueError(f'{self.source_key} cannot list unit kind {unit.kind!r}')
        data = payload.get('data') or {}
        rows = data.get('data') or []
        stubs = [stub for stub in (self._stub(row, extra) for row in rows) if stub is not None]
        return ListPage(stubs, _has_more(rows, page, page_size, data.get('recordsTotal')))

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        # EmsalAdapter subclasses YargitayAdapter with its own BASE_URL.
        if self.source_key != 'tr-yargitay':
            payload = _post_json(
                f'{self.BASE_URL}/aramalist',
                {'data': {'arananKelime': query, 'pageSize': limit, 'pageNumber': 1}},
            )
            if not payload:
                return []
            rows = ((payload.get('data') or {}).get('data')) or []
            return [stub for stub in (self._stub(row) for row in rows) if stub is not None]

        search_q = query
        if len(query.split()) > 3:
            kws = extract_keywords(query)
            if kws:
                search_q = ' '.join(kws[:4])
        resp = _get(
            'https://karararama-services.yargitay.gov.tr/api/kararlar',
            params={'searchText': search_q, 'size': limit, 'page': 0},
        )
        if resp is None:
            return []
        try:
            rows = resp.json().get('content') or []
        except ValueError:
            return []
        results = []
        for row in rows:
            rid = row.get('id')
            if not rid:
                continue
            chamber = row.get('daireAdi') or row.get('daire') or ''
            esas_no = f"{row.get('dosyaYil', '')}/{row.get('dosyaSira', '')}".strip('/')
            karar_no = f"{row.get('kararYil', '')}/{row.get('kararSira', '')}".strip('/')
            results.append(LiveResult(
                external_id=str(rid),
                url=f'{self.BASE_URL}/karar/{rid}',
                title=f"Yargıtay {chamber} E.{esas_no} K.{karar_no}".strip(),
                snippet=row.get('davaTuruTitle') or '',
                metadata={
                    'court_chamber': chamber,
                    'esas_no': esas_no,
                    'karar_no': karar_no,
                    'decision_date': _parse_iso_date(row.get('kararTarihi')),
                    'finality': row.get('ustKararTuruTitle') or '',
                },
            ))
        return results

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        if self.source_key == 'tr-yargitay':
            resp = _get(f'https://karararama-services.yargitay.gov.tr/api/kararlar/karar/{external_id}')
            if resp is None:
                return None
            try:
                data = resp.json()
            except ValueError:
                return None
            html = data.get('kvtcontent') or ''
            if not html:
                return None
            text = _word_html_to_text(html)
            if not text:
                return None
            chamber = data.get('daireAdi') or ''
            esas_no = f"{data.get('dosyaYil', '')}/{data.get('dosyaSira', '')}".strip('/')
            karar_no = f"{data.get('kararYil', '')}/{data.get('kararSira', '')}".strip('/')
            return RawDocument(
                external_id=str(external_id),
                url=f'{self.BASE_URL}/karar/{external_id}',
                title=f"Yargıtay {chamber} E.{esas_no} K.{karar_no}".strip(),
                full_text=text,
                doc_type='decision',
                court_chamber=chamber,
                esas_no=esas_no,
                karar_no=karar_no,
                decision_date=_parse_iso_date(data.get('kararTarihi')),
            )
        resp = _get(f'{self.BASE_URL}/getDokuman', params={'id': external_id})
        if resp is None:
            return None
        try:
            payload = resp.json()
        except Exception:
            return None
        text = _strip_html(payload.get('data') or '')
        if not text:
            return None
        meta = kwargs.get('metadata', {})
        prefix = f'{self.TITLE_PREFIX} ' if self.TITLE_PREFIX else ''
        return RawDocument(
            external_id=external_id, url=f'{self.BASE_URL}/getDokuman?id={external_id}',
            title=f"{prefix}{meta.get('court_chamber', '')} E.{meta.get('esas_no', '')} K.{meta.get('karar_no', '')}",
            full_text=text, doc_type='decision',
            court_chamber=meta.get('court_chamber', ''), esas_no=meta.get('esas_no', ''),
            karar_no=meta.get('karar_no', ''), decision_date=meta.get('decision_date'),
            finality=meta.get('finality', ''),
        )

# --- UYAP Emsal (bölge adliye ve ilk derece mahkemeleri) --------------------

class EmsalAdapter(YargitayAdapter):
    """emsal.uyap.gov.tr: decisions of the regional courts of appeal (BAM)
    and first-instance courts that UYAP publishes as precedent. Same
    backend framework and the same two endpoints as karararama.yargitay
    .gov.tr (verified 2026-10), so only what differs is overridden: the
    court name already arrives complete in `daire` ("Antalya Bölge Adliye
    Mahkemesi 5. Hukuk Dairesi"), and each row carries a finality status
    (`durum`: KESİNLEŞTİ / KESİNLEŞMEDİ) that Yargıtay rows do not have."""

    source_key = 'tr-emsal'
    BASE_URL = 'https://emsal.uyap.gov.tr'
    TITLE_PREFIX = ''

    def _day_body(self, iso_date: str, page: int, page_size: int) -> dict:
        start, end = _day_span(iso_date)
        return {
            'arananKelime': '', 'esasYil': '', 'esasIlkSiraNo': '', 'esasSonSiraNo': '',
            'kararYil': '', 'kararIlkSiraNo': '', 'kararSonSiraNo': '',
            'baslangicTarihi': start, 'bitisTarihi': end,
            'siralama': '1', 'siralamaDirection': 'desc',
            'pageSize': page_size, 'pageNumber': page + 1,
        }


# --- Danıştay ---------------------------------------------------------------

class DanistayAdapter(BaseSourceAdapter):
    source_key = 'tr-danistay'
    pace_group = _ADALET_KARARARAMA
    BASE_URL = 'https://karararama.danistay.gov.tr'
    crawl_unit_kinds = ('keyword', 'day')
    TITLE_PREFIX = 'Danıştay'
    CHAMBER_FIELD = 'daireKurul'

    def list_page(self, unit: CrawlUnit, page: int, page_size: int) -> ListPage:
        if unit.kind == 'keyword':
            payload = _post_json_strict(
                f'{self.BASE_URL}/aramalist',
                {'data': {'andKelimeler': [f'"{unit.value}"'], 'orKelimeler': [],
                          'pageSize': page_size, 'pageNumber': page + 1}},
            )
            extra = {'search_query': unit.value}
        elif unit.kind == 'day':
            start, end = _day_span(unit.value)
            payload = _post_json_strict(f'{self.BASE_URL}/aramadetaylist', {'data': {
                'andKelimeler': [], 'orKelimeler': [], 'notAndKelimeler': [], 'notOrKelimeler': [],
                'daire': '', 'esasYil': '', 'esasIlkSiraNo': '', 'esasSonSiraNo': '',
                'kararYil': '', 'kararIlkSiraNo': '', 'kararSonSiraNo': '',
                'baslangicTarihi': start, 'bitisTarihi': end,
                'mevzuatNumarasi': '', 'mevzuatAdi': '', 'madde': '',
                'siralama': '1', 'siralamaDirection': 'desc',
                'pageSize': page_size, 'pageNumber': page + 1,
            }})
            extra = {}
        else:
            raise ValueError(f'{self.source_key} cannot list unit kind {unit.kind!r}')
        data = payload.get('data') or {}
        rows = data.get('data') or []
        stubs = [stub for stub in (YargitayAdapter._stub(self, row, extra) for row in rows) if stub is not None]
        return ListPage(stubs, _has_more(rows, page, page_size, data.get('recordsTotal')))

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        keywords = extract_keywords(query) or [query]
        payload = _post_json(
            'https://bedesten.adalet.gov.tr/emsal-karar/getEmsalKarar',
            {
                'data': {
                    'itemTypeList': ['DANISTAYKARAR'],
                    'andKelimeler': [],
                    'orKelimeler': keywords,
                    'notKelimeler': [],
                    'pageSize': limit,
                }
            },
            extra_headers={
                'Origin': 'https://karararama.danistay.gov.tr',
                'Referer': 'https://karararama.danistay.gov.tr/',
                'AdaletCurrentPath': '/',
            },
        )
        if not payload:
            return []
        rows = ((payload.get('data') or {}).get('emsalKararList')) or []
        results = []
        for row in rows:
            rid = row.get('documentId') or row.get('id')
            if rid is None:
                continue
            chamber = row.get('birimAdi') or row.get('daireKurul') or ''
            esas_no = row.get('esasNo') or ''
            karar_no = row.get('kararNo') or ''
            results.append(LiveResult(
                external_id=str(rid),
                url=f'{self.BASE_URL}/getDokuman?id={rid}',
                title=f"Danıştay {chamber} E.{esas_no} K.{karar_no}".strip(),
                snippet=row.get('kesinlesmeDurumu') or '',
                metadata={
                    'court_chamber': chamber,
                    'esas_no': esas_no,
                    'karar_no': karar_no,
                    'decision_date': _parse_tr_date(row.get('kararTarihiStr') or row.get('kararTarihi')),
                    'search_query': query,
                },
            ))
        return results

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        meta = kwargs.get('metadata', {})
        aranan = meta.get('search_query') or 'karar'
        resp = _get(
            f'{self.BASE_URL}/getDokuman',
            params={'id': external_id, 'arananKelime': aranan},
            extra_headers={'X-Requested-With': 'XMLHttpRequest'},
        )
        if resp is None:
            return None
        # Danıştay's getDokuman renders the full app shell with the decision
        # HTML embedded HTML-escaped inside it, unlike Yargıtay's clean JSON —
        # extract the escaped <html>...</html> fragment and unescape it.
        page = resp.text
        start = page.find('&lt;html&gt;')
        if start == -1:
            return None
        end = page.find('&lt;/html&gt;', start)
        fragment = page[start: end + len('&lt;/html&gt;')] if end != -1 else page[start:]
        text = _strip_html(html_lib.unescape(fragment))
        if not text:
            return None
        return RawDocument(
            external_id=external_id, url=f'{self.BASE_URL}/getDokuman?id={external_id}',
            title=f"Danıştay {meta.get('court_chamber', '')} E.{meta.get('esas_no', '')} K.{meta.get('karar_no', '')}",
            full_text=text, doc_type='decision',
            court_chamber=meta.get('court_chamber', ''), esas_no=meta.get('esas_no', ''),
            karar_no=meta.get('karar_no', ''), decision_date=meta.get('decision_date'),
        )


# --- mevzuat.gov.tr ---------------------------------------------------------

class MevzuatAdapter(BaseSourceAdapter):
    source_key = 'tr-mevzuat'
    BASE_URL = 'https://www.mevzuat.gov.tr'
    crawl_unit_kinds = ('keyword', 'norm_type')
    # mevzuat.gov.tr's own type codes, each of which lists in full with no
    # search phrase (verified 2026-10; every other code up to 25 returns
    # the unfiltered 19k-row listing, and 23 is an index, not legislation):
    # 1 Kanunlar, 2 Tüzükler, 3 Yönetmelik, 4 KHK, 5 Mülga Kanun, 7 Kurum
    # ve Kuruluş Yönetmelikleri, 8 Üniversite Yönetmelikleri, 9 Tebliğler,
    # 10 Yönetmelik, 19 Cumhurbaşkanı Kararnameleri, 20 Cumhurbaşkanı
    # Kararları, 21 Cumhurbaşkanlığı Yönetmelikleri, 22 Genelgeler.
    NORM_TYPE_CODES = (1, 2, 3, 4, 5, 7, 8, 9, 10, 19, 20, 21, 22)

    def list_page(self, unit: CrawlUnit, page: int, page_size: int) -> ListPage:
        if unit.kind == 'keyword':
            parameters = {
                'AranacakIfade': base64.b64encode(unit.value.encode('utf-8')).decode('ascii'),
                'AranacakYer': 'Icerik', 'TamCumle': False, 'MevzuatTur': 0, 'GenelArama': True,
            }
        elif unit.kind == 'norm_type':
            parameters = {'MevzuatTur': int(unit.value)}
        else:
            raise ValueError(f'{self.source_key} cannot list unit kind {unit.kind!r}')
        payload = _post_json_strict(
            f'{self.BASE_URL}/anasayfa/MevzuatDatatable',
            {'draw': 1, 'start': page * page_size, 'length': page_size, 'parameters': parameters},
        )
        rows = payload.get('data') or []
        stubs = []
        for row in rows:
            tur, tertip, no = row.get('mevzuatTur'), row.get('mevzuatTertip'), row.get('mevzuatNo')
            if no is None:
                continue
            stubs.append(LiveResult(
                external_id=f'{tur}.{tertip}.{no}', url=f"{self.BASE_URL}/{row.get('url') or ''}",
                title=row.get('mevAdi', ''), snippet='',
                metadata={
                    'mevzuat_tur': tur, 'mevzuat_tertip': tertip, 'mevzuat_no': no,
                    'norm_type': row.get('mevzuatTurEnumString', ''),
                },
            ))
        return ListPage(stubs, _has_more(rows, page, page_size, payload.get('recordsTotal')))

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        b64_query = base64.b64encode(query.encode('utf-8')).decode('ascii')
        payload = _post_json(
            f'{self.BASE_URL}/anasayfa/MevzuatDatatable',
            {
                'draw': 1, 'start': 0, 'length': limit,
                'parameters': {
                    'AranacakIfade': b64_query, 'AranacakYer': 'Icerik',
                    'TamCumle': False, 'MevzuatTur': 0, 'GenelArama': True,
                },
            },
        )
        if not payload:
            return []
        rows = payload.get('data') or []
        results = []
        for row in rows:
            tur, tertip, no = row.get('mevzuatTur'), row.get('mevzuatTertip'), row.get('mevzuatNo')
            if no is None:
                continue
            rel_url = row.get('url') or ''
            results.append(LiveResult(
                external_id=f'{tur}.{tertip}.{no}',
                url=f'{self.BASE_URL}/{rel_url}',
                title=row.get('mevAdi', ''),
                snippet='',
                metadata={
                    'mevzuat_tur': tur, 'mevzuat_tertip': tertip, 'mevzuat_no': no,
                    # The API's own human-readable label (e.g. "Kanunlar",
                    # "Kurum ve Kuruluş Yönetmelikleri") — captured verbatim,
                    # not mapped through a hand-maintained code table
                    # (product.md §14.4).
                    'norm_type': row.get('mevzuatTurEnumString', ''),
                },
            ))
        return results

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        meta = kwargs.get('metadata', {})
        tur, tertip, no = meta.get('mevzuat_tur'), meta.get('mevzuat_tertip'), meta.get('mevzuat_no')
        if not (tur and tertip and no):
            try:
                tur, tertip, no = external_id.split('.')
            except ValueError:
                return None
        resp = _get(
            f'{self.BASE_URL}/anasayfa/MevzuatFihristDetayIframe',
            params={'MevzuatTur': tur, 'MevzuatNo': no, 'MevzuatTertip': tertip},
        )
        if resp is None:
            return None
        text = _strip_html(resp.text)
        if not text:
            return None
        return RawDocument(
            external_id=external_id, url=f'{self.BASE_URL}/mevzuat?MevzuatNo={no}&MevzuatTur={tur}&MevzuatTertip={tertip}',
            title='', full_text=text, doc_type='legislation', norm_type=meta.get('norm_type', ''),
        )


# --- AYM (Anayasa Mahkemesi) ------------------------------------------------

class AymAdapter(BaseSourceAdapter):
    """kararlarbilgibankasi.anayasa.gov.tr. Its search endpoint accepts blank
    criteria and pages through the whole archive (all decision types:
    individual applications, norm review, ...), newest first; the rows carry
    a one-line subject, not the decision. The decision itself comes from
    the same endpoint asked for one id: the `icerik` field holds the full
    decision as HTML, which is what the site's own decision page shows.
    (Its download button is behind a captcha; this does not use it.)
    Free-text search is not known, so live search scans a recent window."""

    source_key = 'tr-aym'
    BASE_URL = 'https://kararlarbilgibankasi.anayasa.gov.tr/api'
    SEARCH_WINDOW = 150
    crawl_unit_kinds = ('all',)
    TYPE_LABELS = {
        'BireyselBasvuru': 'Bireysel Başvuru', 'NormDenetimi': 'Norm Denetimi', 'SiyasiParti': 'Siyasi Parti',
        'YuceDivan': 'Yüce Divan', 'YasamaDokunulmazligi': 'Yasama Dokunulmazlığı',
    }

    @staticmethod
    def _url(row: dict) -> str:
        return (f"https://kararlarbilgibankasi.anayasa.gov.tr/BB/{row.get('id')}"
                if row.get('kararTipi') == 'BireyselBasvuru' else '')

    @staticmethod
    def _title(row: dict) -> str:
        if row.get('kararTipi') == 'BireyselBasvuru':
            return (f"AYM {row.get('kararVerenBirimLabel', '')} — {row.get('basvuruAdi', '')} "
                    f"(B.No: {row.get('basvuruNo', '')})")
        label = AymAdapter.TYPE_LABELS.get(row.get('kararTipi'), row.get('kararTipi', ''))
        numbers = ' '.join(filter(None, [row.get('esasNo') and f"E.{row['esasNo']}", row.get('kararNo') and f"K.{row['kararNo']}"]))
        return f'AYM {label} — {numbers}'.strip(' —')

    @staticmethod
    def _metadata(row: dict) -> dict:
        return {
            'karar_tipi': row.get('kararTipi') or '',
            'court_chamber': row.get('kararVerenBirimLabel') or AymAdapter.TYPE_LABELS.get(row.get('kararTipi'), ''),
            'esas_no': row.get('basvuruNo') or row.get('esasNo') or '',
            'karar_no': row.get('kararNo') or '',
            'decision_date': _parse_iso_date(row.get('kararTarihi')),
            'summary': _strip_html(row.get('kararKonusu') or ''),
            'title': AymAdapter._title(row),
            'url': AymAdapter._url(row),
        }

    def list_page(self, unit: CrawlUnit, page: int, page_size: int) -> ListPage:
        if unit.kind != 'all':
            raise ValueError(f'{self.source_key} cannot list unit kind {unit.kind!r}')
        payload = _post_json_strict(f'{self.BASE_URL}/core/public/search', {'page': page, 'size': page_size})
        rows = payload.get('data') or []
        stubs = []
        for row in rows:
            rid = row.get('id')
            if rid is None or not row.get('kararTipi'):
                continue
            meta = self._metadata(row)
            # No document attached: the crawler fetches each decision's text.
            stubs.append(LiveResult(external_id=str(rid), url=meta['url'], title=meta['title'],
                                    snippet=meta['summary'][:300], metadata=meta))
        return ListPage(stubs, _has_more(rows, page, page_size, payload.get('total')))

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        """The full decision, from the search endpoint asked for this id.
        None when the site has no text for it; SourceUnavailable (via
        _post_json_strict) when the site itself fails, so the crawler
        retries instead of writing the decision off."""
        meta = kwargs.get('metadata') or {}
        body = {'id': external_id, 'size': 1}
        if meta.get('karar_tipi'):
            body['kararTipi'] = meta['karar_tipi']
        payload = _post_json_strict(f'{self.BASE_URL}/core/public/search', body)
        rows = payload.get('data') or []
        row = next((r for r in rows if str(r.get('id')) == str(external_id)), None)
        if row is None:
            return None
        text = _word_html_to_text(row.get('icerik') or '')
        if not text:
            return None
        full = self._metadata(row)
        return RawDocument(
            external_id=external_id, url=full['url'] or meta.get('url', ''), title=full['title'] or meta.get('title', ''),
            full_text=text, doc_type='decision', court_chamber=full['court_chamber'], esas_no=full['esas_no'],
            karar_no=full['karar_no'], decision_date=full['decision_date'],
            extra={
                'decision_type': self.TYPE_LABELS.get(row.get('kararTipi'), row.get('kararTipi') or ''),
                'outcome': row.get('kararTuruBasvuruSonucuLabel') or row.get('kararTuruDosyaSonucuLabel') or '',
                'application_date': row.get('basvuruTarihi') or '',
                'gazette_date': row.get('resmiGazeteTarihi') or '',
                'gazette_number': row.get('resmiGazeteSayisi') or '',
                'subject': full['summary'],
            },
        )

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        search_q = query
        if len(query.split()) > 3:
            kws = extract_keywords(query)
            if kws:
                search_q = ' '.join(kws[:4])
        payload = _post_json(
            f'{self.BASE_URL}/core/public/search',
            {'query': search_q, 'page': 1, 'size': limit, 'sort': 'yayinTarihi', 'order': 'desc'},
        )
        if not payload:
            return []
        rows = [row for row in payload.get('data') or [] if row.get('id') is not None and row.get('kararTipi')]
        results = []
        for row in rows[:limit]:
            meta = self._metadata(row)
            results.append(LiveResult(external_id=str(row['id']), url=meta['url'], title=meta['title'],
                                      snippet=meta['summary'][:300], metadata=meta))
        return results



def _parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.split('T')[0]).date()
    except ValueError:
        return None


ADAPTER_REGISTRY: dict[str, type[BaseSourceAdapter]] = {
    'tr-yargitay': YargitayAdapter,
    'tr-emsal': EmsalAdapter,
    'tr-danistay': DanistayAdapter,
    'tr-mevzuat': MevzuatAdapter,
    'tr-aym': AymAdapter,
}
