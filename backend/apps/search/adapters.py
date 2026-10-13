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

None of this has retry/backoff/circuit-breaker hardening yet (technical.md
§6's ingestion-pipeline concerns) — each call has a short timeout and fails
silently to an empty result, which is enough for on-demand query-time use but
not for bulk crawling.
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


@dataclass
class LiveResult:
    external_id: str
    url: str
    title: str
    snippet: str
    provenance: str = 'live_only'
    metadata: dict = field(default_factory=dict)


class BaseSourceAdapter(abc.ABC):
    """One implementation per Source (e.g. YargitayAdapter, MevzuatAdapter)."""

    source_key: str

    def bulk_crawl(
        self, keyword: str | None = None, *, max_pages: int = 5, page_size: int = 20,
    ) -> Iterator[RawDocument]:
        """Yield fully-fetched RawDocuments for one seed keyword's paginated
        results (product.md §14.1). `keyword=None` means "no keyword needed"
        — only AymAdapter supports that (its search endpoint accepts blank
        criteria and paginates the full archive); the other three sites
        reject a blank search term outright (verified directly, not assumed
        — see product.md §14.1), so a keyword is required for them and
        bulk-coverage is built by looping this per seed keyword, one adapter
        call per keyword, from apps.ingestion.crawler."""
        raise NotImplementedError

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
_STYLE_SCRIPT_RE = re.compile(r'<(style|script)\b[^>]*>.*?</\1>', re.IGNORECASE | re.DOTALL)


def _strip_html(raw: str) -> str:
    if not raw:
        return ''
    text = _STYLE_SCRIPT_RE.sub('', raw)  # drop tag AND its content, not just the tags
    text = _BR_RE.sub('\n', text)
    text = _TAG_RE.sub('', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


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
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.post(url, json=body, headers=headers)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _get(url: str, params: dict | None = None, *, extra_headers: dict | None = None) -> httpx.Response | None:
    headers = {'User-Agent': _USER_AGENT}
    if extra_headers:
        headers.update(extra_headers)
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        return resp
    except Exception:
        return None


# --- Yargıtay -------------------------------------------------------------

class YargitayAdapter(BaseSourceAdapter):
    source_key = 'tr-yargitay'
    BASE_URL = 'https://karararama.yargitay.gov.tr'

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        payload = _post_json(
            f'{self.BASE_URL}/aramalist',
            {'data': {'arananKelime': query, 'pageSize': limit, 'pageNumber': 1}},
        )
        if not payload:
            return []
        rows = ((payload.get('data') or {}).get('data')) or []
        results = []
        for row in rows:
            rid = row.get('id')
            if rid is None:
                continue
            results.append(LiveResult(
                external_id=str(rid),
                url=f'{self.BASE_URL}/getDokuman?id={rid}',
                title=f"Yargıtay {row.get('daire', '')} E.{row.get('esasNo', '')} K.{row.get('kararNo', '')}",
                snippet='',
                metadata={
                    'court_chamber': row.get('daire', ''),
                    'esas_no': row.get('esasNo', ''),
                    'karar_no': row.get('kararNo', ''),
                    'decision_date': _parse_tr_date(row.get('kararTarihi')),
                },
            ))
        return results

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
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
        return RawDocument(
            external_id=external_id, url=f'{self.BASE_URL}/getDokuman?id={external_id}',
            title=f"Yargıtay {meta.get('court_chamber', '')} E.{meta.get('esas_no', '')} K.{meta.get('karar_no', '')}",
            full_text=text, doc_type='decision',
            court_chamber=meta.get('court_chamber', ''), esas_no=meta.get('esas_no', ''),
            karar_no=meta.get('karar_no', ''), decision_date=meta.get('decision_date'),
        )

    def bulk_crawl(self, keyword=None, *, max_pages=5, page_size=20):
        if not keyword:
            return
        for page in range(1, max_pages + 1):
            payload = _post_json(
                f'{self.BASE_URL}/aramalist',
                {'data': {'arananKelime': keyword, 'pageSize': page_size, 'pageNumber': page}},
            )
            if not payload:
                return
            rows = ((payload.get('data') or {}).get('data')) or []
            if not rows:
                return
            for row in rows:
                rid = row.get('id')
                if rid is None:
                    continue
                meta = {
                    'court_chamber': row.get('daire', ''),
                    'esas_no': row.get('esasNo', ''),
                    'karar_no': row.get('kararNo', ''),
                    'decision_date': _parse_tr_date(row.get('kararTarihi')),
                }
                doc = self.fetch_document(str(rid), metadata=meta)
                if doc is not None:
                    yield doc
                time.sleep(_CRAWL_DELAY)
            time.sleep(_CRAWL_DELAY)


# --- Danıştay ---------------------------------------------------------------

class DanistayAdapter(BaseSourceAdapter):
    source_key = 'tr-danistay'
    BASE_URL = 'https://karararama.danistay.gov.tr'

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        # OR across extracted keywords, not one exact phrase of the whole
        # question — a natural-language query wrapped whole as an exact
        # phrase (andKelimeler=['"<full question>"']) almost never matches;
        # individual-keyword OR gives real recall, ranked afterward by
        # apps.search.text.keyword_score like every other candidate.
        keywords = extract_keywords(query) or [query]
        payload = _post_json(
            f'{self.BASE_URL}/aramalist',
            {'data': {'andKelimeler': [], 'orKelimeler': [f'"{kw}"' for kw in keywords],
                      'pageSize': limit, 'pageNumber': 1}},
        )
        if not payload:
            return []
        rows = ((payload.get('data') or {}).get('data')) or []
        results = []
        for row in rows:
            rid = row.get('id')
            if rid is None:
                continue
            results.append(LiveResult(
                external_id=str(rid),
                url=f'{self.BASE_URL}/getDokuman?id={rid}',
                title=f"Danıştay {row.get('daireKurul', '')} E.{row.get('esasNo', '')} K.{row.get('kararNo', '')}",
                snippet='',
                metadata={
                    'court_chamber': row.get('daireKurul', ''),
                    'esas_no': row.get('esasNo', ''),
                    'karar_no': row.get('kararNo', ''),
                    'decision_date': _parse_tr_date(row.get('kararTarihi')),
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

    def bulk_crawl(self, keyword=None, *, max_pages=5, page_size=20):
        if not keyword:
            return
        for page in range(1, max_pages + 1):
            payload = _post_json(
                f'{self.BASE_URL}/aramalist',
                {'data': {'andKelimeler': [f'"{keyword}"'], 'orKelimeler': [],
                          'pageSize': page_size, 'pageNumber': page}},
            )
            if not payload:
                return
            rows = ((payload.get('data') or {}).get('data')) or []
            if not rows:
                return
            for row in rows:
                rid = row.get('id')
                if rid is None:
                    continue
                meta = {
                    'court_chamber': row.get('daireKurul', ''),
                    'esas_no': row.get('esasNo', ''),
                    'karar_no': row.get('kararNo', ''),
                    'decision_date': _parse_tr_date(row.get('kararTarihi')),
                    'search_query': keyword,
                }
                doc = self.fetch_document(str(rid), metadata=meta)
                if doc is not None:
                    yield doc
                time.sleep(_CRAWL_DELAY)
            time.sleep(_CRAWL_DELAY)


# --- mevzuat.gov.tr ---------------------------------------------------------

class MevzuatAdapter(BaseSourceAdapter):
    source_key = 'tr-mevzuat'
    BASE_URL = 'https://www.mevzuat.gov.tr'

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

    def bulk_crawl(self, keyword=None, *, max_pages=5, page_size=20):
        if not keyword:
            return
        b64_query = base64.b64encode(keyword.encode('utf-8')).decode('ascii')
        for page in range(max_pages):
            start = page * page_size
            payload = _post_json(
                f'{self.BASE_URL}/anasayfa/MevzuatDatatable',
                {
                    'draw': 1, 'start': start, 'length': page_size,
                    'parameters': {
                        'AranacakIfade': b64_query, 'AranacakYer': 'Icerik',
                        'TamCumle': False, 'MevzuatTur': 0, 'GenelArama': True,
                    },
                },
            )
            if not payload:
                return
            rows = payload.get('data') or []
            if not rows:
                return
            for row in rows:
                tur, tertip, no = row.get('mevzuatTur'), row.get('mevzuatTertip'), row.get('mevzuatNo')
                if no is None:
                    continue
                meta = {
                    'mevzuat_tur': tur, 'mevzuat_tertip': tertip, 'mevzuat_no': no,
                    'norm_type': row.get('mevzuatTurEnumString', ''),
                }
                doc = self.fetch_document(f'{tur}.{tertip}.{no}', metadata=meta)
                if doc is not None:
                    if not doc.title:
                        doc.title = row.get('mevAdi', '')
                    yield doc
                time.sleep(_CRAWL_DELAY)
            time.sleep(_CRAWL_DELAY)


# --- AYM (Anayasa Mahkemesi) ------------------------------------------------

class AymAdapter(BaseSourceAdapter):
    """See module docstring: server-side free-text field not identified this
    session, so this scans a bounded window of recent decisions and ranks
    client-side. Real government data, honestly limited recall — not the
    same guarantee as the other three adapters."""

    source_key = 'tr-aym'
    BASE_URL = 'https://kararlarbilgibankasi.anayasa.gov.tr/api'
    SEARCH_WINDOW = 150

    def live_search(self, query: str, filters: dict, *, limit: int = 5) -> list[LiveResult]:
        keywords = extract_keywords(query)
        if not keywords:
            return []
        payload = _post_json(f'{self.BASE_URL}/core/public/search', {'page': 0, 'size': self.SEARCH_WINDOW})
        if not payload:
            return []
        rows = payload.get('data') or []

        def score(row: dict) -> int:
            haystack = f"{row.get('basvuruAdi', '')} {row.get('kararKonusu', '')}"
            return keyword_score(haystack, keywords)

        scored = [(score(row), row) for row in rows]
        scored = [(s, row) for s, row in scored if s > 0]
        scored.sort(key=lambda pair: pair[0], reverse=True)

        results = []
        for _, row in scored[:limit]:
            rid = row.get('id')
            if rid is None:
                continue
            results.append(LiveResult(
                external_id=str(rid),
                url=f"https://kararlarbilgibankasi.anayasa.gov.tr/BB/{rid}" if row.get('kararTipi') == 'BireyselBasvuru' else '',
                title=f"AYM {row.get('kararVerenBirimLabel', '')} — {row.get('basvuruAdi', '')} (B.No: {row.get('basvuruNo', '')})",
                snippet=(row.get('kararKonusu') or '')[:300],
                metadata={
                    'court_chamber': row.get('kararVerenBirimLabel', ''),
                    'esas_no': row.get('basvuruNo', ''),
                    'karar_no': '',
                    'decision_date': _parse_iso_date(row.get('kararTarihi')),
                    'summary': row.get('kararKonusu') or '',
                },
            ))
        return results

    def fetch_document(self, external_id: str, **kwargs) -> RawDocument | None:
        # No PDF text extraction in this pass — the summary captured during
        # live_search (kararKonusu) is used as full_text by the caller
        # instead of calling this. Kept for interface completeness.
        meta = kwargs.get('metadata', {})
        summary = meta.get('summary', '')
        if not summary:
            return None
        return RawDocument(
            external_id=external_id, url='', title='', full_text=summary, doc_type='decision',
            court_chamber=meta.get('court_chamber', ''), esas_no=meta.get('esas_no', ''),
            decision_date=meta.get('decision_date'),
        )

    def bulk_crawl(self, keyword=None, *, max_pages=250, page_size=100):
        # Unlike the other three sites, AYM's search endpoint accepts blank
        # criteria and paginates the real full archive (verified directly:
        # a blank-criteria call returned "total": 24948) — `keyword` is
        # ignored, a full-archive backfill needs no seed keywords at all.
        for page in range(max_pages):
            payload = _post_json(f'{self.BASE_URL}/core/public/search', {'page': page, 'size': page_size})
            if not payload:
                return
            rows = payload.get('data') or []
            if not rows:
                return
            for row in rows:
                rid = row.get('id')
                summary = row.get('kararKonusu') or ''
                if rid is None or not summary:
                    continue
                yield RawDocument(
                    external_id=str(rid),
                    url=f"https://kararlarbilgibankasi.anayasa.gov.tr/BB/{rid}" if row.get('kararTipi') == 'BireyselBasvuru' else '',
                    title=f"AYM {row.get('kararVerenBirimLabel', '')} — {row.get('basvuruAdi', '')} (B.No: {row.get('basvuruNo', '')})",
                    full_text=summary, doc_type='decision',
                    court_chamber=row.get('kararVerenBirimLabel', ''), esas_no=row.get('basvuruNo', ''),
                    decision_date=_parse_iso_date(row.get('kararTarihi')),
                )
            time.sleep(_CRAWL_DELAY)
            total = payload.get('total')
            if total is not None and (page + 1) * page_size >= total:
                return


def _parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.split('T')[0]).date()
    except ValueError:
        return None


ADAPTER_REGISTRY: dict[str, type[BaseSourceAdapter]] = {
    'tr-yargitay': YargitayAdapter,
    'tr-danistay': DanistayAdapter,
    'tr-mevzuat': MevzuatAdapter,
    'tr-aym': AymAdapter,
}
