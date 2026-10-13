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

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.documents.models import Document
from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY, CrawlUnit, LiveResult, RawDocument, SourceUnavailable

from .models import CrawlJob

# A broad-coverage default so a keyword crawl is usable without curating a
# seed list first — common Turkish legal topics spanning civil, labour,
# criminal, administrative and tax matters.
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

# Pause between listing pages, and between document fetches within a page.
# Overridable per source through Source.config, e.g. {"crawl_delay_seconds": 2}.
DEFAULT_STEP_DELAY_SECONDS = 1.0
DEFAULT_FETCH_DELAY_SECONDS = 0.4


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
            return [CrawlUnit('norm_type', str(code)) for code in adapter.NORM_TYPE_CODES]
    elif job.mode == CrawlJob.Mode.DATE_RANGE:
        if 'day' in kinds and job.date_from and job.date_to and job.date_from <= job.date_to:
            days = (job.date_to - job.date_from).days
            # Newest first: the recent decisions are the ones users ask about.
            return [CrawlUnit('day', (job.date_to - timedelta(days=i)).isoformat()) for i in range(days + 1)]
    elif job.mode == CrawlJob.Mode.SEED_KEYWORDS:
        if 'keyword' in kinds:
            return [CrawlUnit('keyword', kw) for kw in (job.seed_keywords or DEFAULT_SEED_KEYWORDS)]
    raise CrawlConfigError(f'{job.source.key} does not support a "{job.mode}" crawl with these parameters.')


def describe_unit(unit: CrawlUnit) -> str:
    return {
        'keyword': f'"{unit.value}"',
        'day': unit.value,
        'norm_type': f'mevzuat türü {unit.value}',
        'all': 'tam liste',
    }[unit.kind]


def new_run_token() -> str:
    return secrets.token_hex(8)


def _persist(source: Source, raw: RawDocument, stub: LiveResult, existing: Document | None) -> None:
    title = raw.title or stub.title
    if existing is not None:
        existing.full_text = raw.full_text or existing.full_text
        existing.title = title or existing.title
        existing.finality = raw.finality or existing.finality
        existing.save(update_fields=['full_text', 'title', 'finality'])
        return
    Document.objects.create(
        source=source, external_id=raw.external_id, url=raw.url or stub.url, title=title,
        doc_type=raw.doc_type, court_chamber=raw.court_chamber, decision_date=raw.decision_date,
        esas_no=raw.esas_no, karar_no=raw.karar_no, norm_type=raw.norm_type, finality=raw.finality,
        full_text=raw.full_text,
    )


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
        listing = adapter.list_page(unit, page, job.page_size)
    except SourceUnavailable as exc:
        return _listing_failed(job, str(exc))
    except Exception:
        _fail(job, traceback.format_exc())
        return None

    config = job.source.config or {}
    fetch_delay = float(config.get('crawl_fetch_delay_seconds', DEFAULT_FETCH_DELAY_SECONDS))
    created = updated = skipped = failed = 0
    existing_by_id = {
        doc.external_id: doc
        for doc in Document.objects.filter(source=job.source, external_id__in=[s.external_id for s in listing.stubs])
    }
    for stub in listing.stubs:
        existing = existing_by_id.get(stub.external_id)
        if existing is not None and not job.refresh_existing:
            skipped += 1
            continue
        raw = stub.document
        if raw is None:
            try:
                raw = adapter.fetch_document(stub.external_id, metadata=stub.metadata)
            except Exception:
                raw = None
            time.sleep(fetch_delay)
        if raw is None or not raw.full_text.strip():
            failed += 1
            continue
        _persist(job.source, raw, stub, existing)
        if existing is None:
            created += 1
        else:
            updated += 1

    unit_done = (
        not listing.has_more
        or (job.mode == CrawlJob.Mode.SEED_KEYWORDS and page + 1 >= job.max_pages)
        or (job.stop_at_known and created == 0)
    )
    cursor = {'token': token, 'unit': unit_index + 1, 'page': 0} if unit_done else \
             {'token': token, 'unit': unit_index, 'page': page + 1}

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


def _listing_failed(job: CrawlJob, message: str) -> float | None:
    failures = job.consecutive_failures + 1
    log = f'[{timezone.now():%Y-%m-%d %H:%M}] {message}\n{job.error_log}'[:8000]
    if failures >= MAX_CONSECUTIVE_FAILURES:
        CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.RUNNING).update(
            status=CrawlJob.Status.PAUSED, consecutive_failures=failures, error_log=log,
            current_status_note=f'Kaynak {failures} kez yanıt vermedi; tarama duraklatıldı.',
        )
        return None
    CrawlJob.objects.filter(id=job.id).update(consecutive_failures=failures, error_log=log)
    return float(min(_BACKOFF_BASE_SECONDS * 2 ** (failures - 1), _BACKOFF_CAP_SECONDS))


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
    resumed = CrawlJob.objects.filter(id=job.id, status=CrawlJob.Status.PAUSED).update(
        status=CrawlJob.Status.RUNNING, consecutive_failures=0, current_status_note='',
    )
    if resumed:
        job.refresh_from_db()
        start_job(job)
    return bool(resumed)


def cancel_job(job: CrawlJob) -> bool:
    return bool(CrawlJob.objects.filter(id=job.id, status__in=CrawlJob.ACTIVE_STATUSES).update(
        status=CrawlJob.Status.CANCELLED, finished_at=timezone.now(), current_status_note='',
    ))


def has_active_job(source: Source) -> bool:
    return CrawlJob.objects.filter(source=source, status__in=CrawlJob.ACTIVE_STATUSES).exists()
