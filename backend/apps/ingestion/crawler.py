"""Crawl orchestration (product.md §14.1, development-plan-v2.md Phase 2).

A crawl job is a list of *units* (one keyword, one calendar day, one
legislation type, or a source's whole listing — see CrawlUnit) walked one
listing page at a time. `run_step` processes exactly one page and records
where it got to, and apps.ingestion.tasks chains one Celery task per step.
That shape is what makes a crawl survive a restart, pause and resume, and
skip what it already has: nothing is held in memory between pages.

Documents are written to the same Document table live search writes to.
Embeddings are not computed here — apps.search.tasks drains that backlog
separately, so a slow or broken embedding model can never stall crawling.
"""

import secrets
import time
import traceback
from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.documents import extraction
from apps.documents.indexing import index_document
from apps.documents.models import Document
from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY, CrawlUnit, LiveResult, RateLimited, RawDocument, SourceUnavailable

from .models import CrawlJob

# A broad-coverage default so a keyword crawl is usable without curating a
# seed list first — common Turkish legal topics spanning civil, labour,
# criminal, administrative and tax matters.
# Days per unit of a date-range crawl.
UNIT_DAYS = 7

DEFAULT_SEED_KEYWORDS = [
    'tazminat', 'boşanma', 'nafaka', 'velayet', 'kira sözleşmesi', 'kira bedeli tespiti',
    'iş sözleşmesi feshi', 'kıdem tazminatı', 'ihbar tazminatı', 'miras', 'tapu iptali tescil',
    'icra takibi', 'itirazın iptali', 'vergi cezası', 'idari işlemin iptali', 'ceza',
    'hükmün açıklanmasının geri bırakılması', 'trafik kazası', 'manevi tazminat', 'haksız fiil',
    'sözleşmenin feshi', 'alacak davası', 'işe iade', 'ecrimisil', 'kamulaştırma',
]

# Listing failures in a row before the job pauses itself. With the backoff
# below that is roughly half an hour of a site being unreachable.
MAX_CONSECUTIVE_FAILURES = 5
_BACKOFF_BASE_SECONDS = 60
_BACKOFF_CAP_SECONDS = 900

# Pause between listing pages of one job. Overridable per source through
# Source.config, e.g. {"crawl_delay_seconds": 2}.
DEFAULT_STEP_DELAY_SECONDS = 1.0
# The least time between any two requests to one pace group (a site, or
# sites sharing infrastructure), whichever job and worker makes them (see
# _pace). Whole seconds: the cache's expiry is. Per group in
# settings.CRAWL_PACE_SECONDS; per source in Source.config as
# {"crawl_min_interval_seconds": 2}.
DEFAULT_MIN_INTERVAL_SECONDS = 1
_PACE_MAX_WAIT_SECONDS = 600

# A 429 means "slower": the group's interval is doubled (up to 8x) for
# SLOWDOWN_HOURS, and the job waits at least RATE_LIMIT_BACKOFF_SECONDS.
MAX_SLOWDOWN = 8
SLOWDOWN_HOURS = 6
QUIET_MINUTES = 20
RATE_LIMIT_BACKOFF_SECONDS = 300
_RATE_LIMIT_BACKOFF_CAP_SECONDS = 3600


class CrawlConfigError(ValueError):
    """The job asks for something its source's adapter cannot do."""


def default_mode_for(adapter_cls) -> str:
    kinds = adapter_cls.crawl_unit_kinds
    if 'all' in kinds:
        return CrawlJob.Mode.FULL
    return CrawlJob.Mode.SEED_KEYWORDS


def supported_modes(adapter_cls) -> list[str]:
    kinds = adapter_cls.crawl_unit_kinds
    modes = []
    if 'all' in kinds or 'norm_type' in kinds:
        modes.append(CrawlJob.Mode.FULL)
    if 'day' in kinds:
        modes.append(CrawlJob.Mode.DATE_RANGE)
    if 'keyword' in kinds:
        modes.append(CrawlJob.Mode.SEED_KEYWORDS)
    return modes


def units_for(job: CrawlJob, adapter) -> list[CrawlUnit]:
    """The job's full, ordered unit list. Derived from the job's parameters
    every time rather than stored, so the cursor is just an index into it."""
    kinds = adapter.crawl_unit_kinds
    if job.mode == CrawlJob.Mode.FULL:
        if 'all' in kinds:
            return [CrawlUnit('all')]
        if 'norm_type' in kinds:
            codes = job.norm_type_codes or [str(c) for c in adapter.NORM_TYPE_CODES]
            return [CrawlUnit('norm_type', str(code)) for code in codes]
    elif job.mode == CrawlJob.Mode.DATE_RANGE:
        if 'day' in kinds and job.date_from and job.date_to and job.date_from <= job.date_to:
            # A week per unit, newest first (the recent decisions are the
            # ones users ask about). Per day, a stretch with nothing
            # published cost one request a day; Danıştay publishes months
            # late, so a backfill from today spent its first hours on empty
            # days. A busy week simply has more pages.
            units, end = [], job.date_to
            while end >= job.date_from:
                start = max(job.date_from, end - timedelta(days=UNIT_DAYS - 1))
                units.append(CrawlUnit('day', start.isoformat() if start == end else f'{start.isoformat()}..{end.isoformat()}'))
                end = start - timedelta(days=1)
            return units
    elif job.mode == CrawlJob.Mode.SEED_KEYWORDS:
        if 'keyword' in kinds:
            return [CrawlUnit('keyword', kw) for kw in (job.seed_keywords or DEFAULT_SEED_KEYWORDS)]
    raise CrawlConfigError(f'{job.source.key} does not support a "{job.mode}" crawl with these parameters.')


def describe_unit(unit: CrawlUnit) -> str:
    return {
        'keyword': f'"{unit.value}"',
        'day': unit.value.replace('..', ' – '),
        'norm_type': f'mevzuat türü {unit.value}',
        'all': 'tam liste',
    }[unit.kind]


# Human-readable labels for mevzuat.gov.tr's own norm type codes
# (MevzuatAdapter.NORM_TYPE_CODES), shown in the admin crawler UI.
NORM_TYPE_LABELS = {
    '1': 'Kanunlar',
    '2': 'Tüzükler',
    '3': 'Yönetmelik',
    '4': 'KHK',
    '5': 'Mülga Kanun',
    '7': 'Kurum ve Kuruluş Yönetmelikleri',
    '8': 'Üniversite Yönetmelikleri',
    '9': 'Tebliğler',
    '10': 'Yönetmelik',
    '19': 'Cumhurbaşkanı Kararnameleri',
    '20': 'Cumhurbaşkanı Kararları',
    '21': 'Cumhurbaşkanlığı Yönetmelikleri',
    '22': 'Genelgeler',
}


def norm_type_choices(adapter_cls) -> list[dict[str, str]]:
    """[{code, label}] for a mevzuat-capable adapter; [] for every other
    source. The admin crawler UI renders this as a multi-select."""
    if adapter_cls is None:
        return []
    codes = getattr(adapter_cls, 'NORM_TYPE_CODES', None)
    if not codes:
        return []
    return [
        {'code': str(code), 'label': NORM_TYPE_LABELS.get(str(code), f'Tür {code}')}
        for code in codes
    ]


def new_run_token() -> str:
    return secrets.token_hex(8)


def pace_group(source: Source) -> str:
    adapter_cls = ADAPTER_REGISTRY.get(source.key)
    return getattr(adapter_cls, 'pace_group', None) or source.key


def pace_interval(source: Source) -> int:
    """Seconds between requests to this source's group, slowdown included."""
    from django.conf import settings

    group = pace_group(source)
    base = (source.config or {}).get('crawl_min_interval_seconds')
    if base is None:
        base = settings.CRAWL_PACE_SECONDS.get(group, DEFAULT_MIN_INTERVAL_SECONDS)
    slowdown = int(cache.get(f'crawl-slowdown:{group}', 1) or 1)
    return max(1, int(round(float(base)))) * slowdown


def slow_down(source: Source) -> int:
    """Doubles the group's interval after a 429, up to MAX_SLOWDOWN times.
    Returns the new factor."""
    group = pace_group(source)
    key = f'crawl-slowdown:{group}'
    factor = min(int(cache.get(key, 1) or 1) * 2, MAX_SLOWDOWN)
    cache.set(key, factor, timeout=SLOWDOWN_HOURS * 3600)
    cache.set(f'crawl-hold:{group}', 1, timeout=QUIET_MINUTES * 60)
    return factor


def speed_up(source: Source) -> int:
    """After QUIET_MINUTES without a 429, halves the group's slowdown (down
    to the base interval), then waits as long again before the next step.
    With slow_down this finds the fastest rate the site tolerates instead
    of staying slow for hours after one refusal. Returns the factor."""
    group = pace_group(source)
    key = f'crawl-slowdown:{group}'
    factor = int(cache.get(key, 1) or 1)
    if factor <= 1 or cache.get(f'crawl-hold:{group}'):
        return factor
    factor //= 2
    cache.set(key, factor, timeout=SLOWDOWN_HOURS * 3600)
    cache.set(f'crawl-hold:{group}', 1, timeout=QUIET_MINUTES * 60)
    return factor


def _pace(source: Source) -> None:
    """Waits until this source's pace group may be asked again. A slot is a
    cache key that lives for the interval; whoever creates it may make one
    request. With the cache shared (Redis in production), every job on
    every worker that reaches the same infrastructure takes turns, instead
    of adding their rates together."""
    interval = pace_interval(source)
    key = f'crawl-pace:{pace_group(source)}'
    waited = 0.0
    while not cache.add(key, 1, timeout=interval):
        if waited >= _PACE_MAX_WAIT_SECONDS:
            break   # a slot cannot outlive its expiry; this only guards against a broken cache
        time.sleep(0.25)
        waited += 0.25


def _persist(source: Source, raw: RawDocument, stub: LiveResult, existing: Document | None) -> Document:
    """Stores the document as the listing describes it, then lets its own
    text correct and complete that (apps.documents.indexing)."""
    title = raw.title or stub.title
    if existing is not None:
        document = existing
        document.full_text = raw.full_text or existing.full_text
        document.title = title or existing.title
        document.finality = raw.finality or existing.finality
        for field in ('esas_no', 'karar_no', 'decision_date', 'court_chamber'):
            value = getattr(raw, field)
            if value:
                setattr(document, field, value)
    else:
        document = Document(
            source=source, external_id=raw.external_id, url=raw.url or stub.url, title=title,
            doc_type=raw.doc_type, court_chamber=raw.court_chamber, decision_date=raw.decision_date,
            esas_no=raw.esas_no, karar_no=raw.karar_no, norm_type=raw.norm_type, finality=raw.finality,
            full_text=raw.full_text,
        )
    return index_document(document, source_facts=raw.extra)


def _fail(job: CrawlJob, message: str) -> None:
    CrawlJob.objects.filter(id=job.id).update(
        status=CrawlJob.Status.ERROR, error_log=message, finished_at=timezone.now(), current_status_note='',
    )


def run_step(job_id, token: str) -> float | None:
    """Processes one listing page of the job. Returns how many seconds to
    wait before the next step, or None when there is no next step (finished,
    paused, cancelled, failed, or this chain has been superseded)."""
    job = CrawlJob.objects.select_related('source').filter(id=job_id).first()
    if job is None or job.cursor.get('token') != token:
        return None  # a resume started a newer chain; let that one carry on
    if job.status == CrawlJob.Status.PENDING:
        CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.PENDING).update(
            status=CrawlJob.Status.RUNNING, started_at=timezone.now(),
        )
    elif job.status != CrawlJob.Status.RUNNING:
        return None

    adapter_cls = ADAPTER_REGISTRY.get(job.source.key)
    if adapter_cls is None:
        _fail(job, f'No adapter registered for source {job.source.key}')
        return None
    adapter = adapter_cls()
    try:
        units = units_for(job, adapter)
    except CrawlConfigError as exc:
        _fail(job, str(exc))
        return None

    unit_index = int(job.cursor.get('unit', 0))
    page = int(job.cursor.get('page', 0))
    if unit_index >= len(units):
        return _finish(job)
    unit = units[unit_index]

    note = f'Taranıyor: {describe_unit(unit)} — sayfa {page + 1} ({unit_index + 1}/{len(units)})'
    CrawlJob.objects.filter(id=job.id).update(current_status_note=note[:255])

    try:
        _pace(job.source)
        listing = adapter.list_page(unit, page, job.page_size)
    except RateLimited as exc:
        return _rate_limited(job, exc)
    except SourceUnavailable as exc:
        return _listing_failed(job, str(exc))
    except Exception:
        _fail(job, traceback.format_exc())
        return None

    config = job.source.config or {}
    created = updated = skipped = failed = 0
    interrupted: SourceUnavailable | None = None
    rejected: list[str] = []
    existing_by_id = {
        doc.external_id: doc
        for doc in Document.objects.filter(source=job.source, external_id__in=[s.external_id for s in listing.stubs])
    }
    floor = job.date_from if job.mode == CrawlJob.Mode.FULL else None
    for stub in listing.stubs:
        decided = (stub.metadata or {}).get('decision_date')
        if floor and decided and decided < floor:
            # Older than the job asks for. A listing that is not in date
            # order (AYM's) is still read to the end; only the fetch is saved.
            skipped += 1
            continue
        existing = existing_by_id.get(stub.external_id)
        if existing is not None and not job.refresh_existing:
            skipped += 1
            continue
        raw = stub.document
        if raw is None:
            _pace(job.source)
            try:
                raw = adapter.fetch_document(stub.external_id, metadata=stub.metadata)
            except SourceUnavailable as exc:
                # The site, not the document, is the problem: stop here and
                # do this page again later. What was stored stays stored and
                # is skipped next time; nothing is written off as unreadable.
                interrupted = exc
                break
            except Exception:
                raw = None
        if raw is None or not raw.full_text.strip():
            failed += 1
            continue
        reason = extraction.rejection_reason(extraction.clean_text(raw.full_text), raw.doc_type)
        if reason:
            # Not a document: an error page, an empty shell, a fragment.
            # Counted and noted, never stored.
            failed += 1
            rejected.append(f'{stub.external_id}: {reason}')
            continue
        _persist(job.source, raw, stub, existing)
        if existing is None:
            created += 1
        else:
            updated += 1

    if rejected:
        _note_rejections(job, rejected)
    if interrupted is not None:
        return _page_interrupted(job, token, interrupted, created, updated, skipped, failed)

    speed_up(job.source)   # a whole page went through: perhaps the site allows more now
    known_streak = 0 if created else int(job.cursor.get('known_streak', 0)) + 1
    unit_done = (
        not listing.has_more
        or (job.mode == CrawlJob.Mode.SEED_KEYWORDS and page + 1 >= job.max_pages)
        or (job.stop_at_known and created == 0)
        or (job.known_pages_to_stop and known_streak >= job.known_pages_to_stop)
    )
    cursor = {'token': token, 'unit': unit_index + 1, 'page': 0, 'known_streak': 0} if unit_done else \
             {'token': token, 'unit': unit_index, 'page': page + 1, 'known_streak': known_streak}

    # Counters and cursor only, and only if this chain still owns the job:
    # a pause, cancel or resume that arrived while the page was being
    # fetched must not be overwritten by a stale copy of the row.
    still_ours = CrawlJob.objects.filter(id=job.id, cursor__token=token).update(
        cursor=cursor,
        consecutive_failures=0,
        documents_created=F('documents_created') + created,
        documents_updated=F('documents_updated') + updated,
        documents_skipped=F('documents_skipped') + skipped,
        documents_failed=F('documents_failed') + failed,
        queries_processed=F('queries_processed') + (1 if unit_done else 0),
    )
    if not still_ours:
        return None
    if cursor['unit'] >= len(units):
        job.refresh_from_db()
        return _finish(job)
    if not CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.RUNNING).exists():
        return None
    return float(config.get('crawl_delay_seconds', DEFAULT_STEP_DELAY_SECONDS))


def _finish(job: CrawlJob) -> None:
    now = timezone.now()
    # One transaction, so nobody can observe a finished job whose source
    # still shows the previous sync time.
    with transaction.atomic():
        finished = CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.RUNNING).update(
            status=CrawlJob.Status.DONE, finished_at=now, current_status_note='',
        )
        if finished:
            Source.objects.filter(id=job.source_id).update(last_synced_at=now)
    return None


def _listing_failed(job: CrawlJob, message: str, *, note: str = '') -> float | None:
    failures = job.consecutive_failures + 1
    log = f'[{timezone.now():%Y-%m-%d %H:%M}] {message}\n{job.error_log}'[:8000]
    if failures >= MAX_CONSECUTIVE_FAILURES:
        CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.RUNNING).update(
            status=CrawlJob.Status.PAUSED, consecutive_failures=failures, error_log=log,
            current_status_note=f'Kaynak {failures} kez yanıt vermedi; tarama duraklatıldı.',
        )
        return None
    delay = float(min(_BACKOFF_BASE_SECONDS * 2 ** (failures - 1), _BACKOFF_CAP_SECONDS))
    CrawlJob.objects.filter(id=job.id).update(
        consecutive_failures=failures, error_log=log,
        current_status_note=(note or f'Kaynak yanıt vermedi; {int(delay)} sn sonra yeniden denenecek.')[:255],
    )
    return delay


def _note_rejections(job: CrawlJob, rejected: list[str]) -> None:
    stamp = f'{timezone.now():%Y-%m-%d %H:%M}'
    lines = '\n'.join(f'[{stamp}] belge alınmadı — {line}' for line in rejected)
    CrawlJob.objects.filter(id=job.id).update(error_log=(lines + '\n' + (job.error_log or ''))[:8000])
    job.error_log = (lines + '\n' + (job.error_log or ''))[:8000]


def _page_interrupted(job, token, exc, created, updated, skipped, failed) -> float | None:
    """A page cut short by the site: keep the counts, leave the cursor on
    this page, and wait as for a failed listing."""
    still_ours = CrawlJob.objects.filter(id=job.id, cursor__token=token).update(
        documents_created=F('documents_created') + created,
        documents_updated=F('documents_updated') + updated,
        documents_skipped=F('documents_skipped') + skipped,
        documents_failed=F('documents_failed') + failed,
    )
    if not still_ours:
        return None
    if isinstance(exc, RateLimited):
        return _rate_limited(job, exc)
    return _listing_failed(job, str(exc))


def _rate_limited(job: CrawlJob, exc: RateLimited) -> float | None:
    """The site said we ask too often. Slow the whole pace group down, and
    wait longer than for an ordinary failure: retrying soon would only
    prolong the block."""
    factor = slow_down(job.source)
    failures = job.consecutive_failures + 1
    wait = max(exc.retry_after or 0,
               min(RATE_LIMIT_BACKOFF_SECONDS * 2 ** (failures - 1), _RATE_LIMIT_BACKOFF_CAP_SECONDS))
    note = (f'Kaynak çok sık istek yaptığımızı bildirdi (429); istek aralığı {pace_interval(job.source)} sn '
            f'oldu ({factor}x), {int(wait // 60)} dk sonra sürecek.')
    delay = _listing_failed(job, str(exc), note=note)
    return None if delay is None else float(wait)


# --- starting and controlling jobs -------------------------------------------

def start_job(job: CrawlJob) -> None:
    """Queues the first step of a new or resumed job under a fresh token,
    which also retires any step still queued from before a pause."""
    from .tasks import crawl_step

    token = new_run_token()
    job.cursor = {**(job.cursor or {}), 'token': token}
    job.cursor.setdefault('unit', 0)
    job.cursor.setdefault('page', 0)
    job.save(update_fields=['cursor'])
    crawl_step.delay(str(job.id), token)


def pause_job(job: CrawlJob) -> bool:
    return bool(CrawlJob.objects.filter(
        id=job.id, status__in=[CrawlJob.Status.PENDING, CrawlJob.Status.RUNNING],
    ).update(status=CrawlJob.Status.PAUSED, current_status_note='Duraklatıldı.'))


def resume_job(job: CrawlJob) -> bool:
    # A person resuming a job has seen its errors; they start over with it.
    resumed = CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.PAUSED).update(
        status=CrawlJob.Status.RUNNING, consecutive_failures=0, current_status_note='', error_log='',
    )
    if resumed:
        job.refresh_from_db()
        start_job(job)
    return bool(resumed)


def cancel_job(job: CrawlJob) -> bool:
    return bool(CrawlJob.objects.filter(id=job.id, status__in=CrawlJob.ACTIVE_STATUSES).update(
        status=CrawlJob.Status.CANCELLED, finished_at=timezone.now(), current_status_note='', error_log='',
    ))


def has_active_job(source: Source, kind: str = CrawlJob.Kind.BACKFILL) -> bool:
    return CrawlJob.objects.filter(source=source, kind=kind, status__in=CrawlJob.ACTIVE_STATUSES).exists()


def start_daily_job(source: Source, adapter_cls, *, thorough: bool = False) -> CrawlJob | None:
    """Starts the source's daily job, unless its previous one is still
    unfinished. A backfill running on the same source does not matter.

    Date-listable sources re-read the last CRAWL_INCREMENTAL_LOOKBACK_DAYS
    days: courts publish late, and documents already stored cost one
    listing row each, not a fetch. The others read their listing until
    CRAWL_DAILY_KNOWN_PAGES pages in a row bring nothing new, which assumes
    the newest come first; `thorough` reads the whole listing instead, once
    a week, so anything that ordering hides is still found."""
    from django.conf import settings

    if has_active_job(source, CrawlJob.Kind.DAILY):
        return None
    today = timezone.localdate()
    if 'day' in adapter_cls.crawl_unit_kinds:
        job = CrawlJob.objects.create(
            source=source, kind=CrawlJob.Kind.DAILY, mode=CrawlJob.Mode.DATE_RANGE, page_size=100,
            date_from=today - timedelta(days=settings.CRAWL_INCREMENTAL_LOOKBACK_DAYS), date_to=today,
        )
    else:
        job = CrawlJob.objects.create(
            source=source, kind=CrawlJob.Kind.DAILY, mode=CrawlJob.Mode.FULL, page_size=100,
            known_pages_to_stop=0 if thorough else settings.CRAWL_DAILY_KNOWN_PAGES,
        )
    start_job(job)
    return job
