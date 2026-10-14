from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import mail_admins
from django.utils import timezone


@shared_task
def ping() -> str:
    """Round-trip check that a worker is consuming from the broker — used by
    `make worker-check`, and the one task that exists before any real
    background work (crawling, embedding) has been moved onto the queue."""
    return 'pong'


def operations_problems(since) -> list[str]:
    """What went wrong since `since` that someone should look at, one line
    each. Empty when nothing did."""
    from apps.documents.models import Document
    from apps.ingestion.models import CrawlJob
    from apps.jurisdictions.models import Source
    from apps.rag.models import CitationReport
    from apps.uyap.models import UyapBridgeDevice

    lines = []

    failed = CrawlJob.objects.filter(status=CrawlJob.Status.ERROR, finished_at__gte=since).select_related('source')
    for job in failed:
        lines.append(f'Tarama hata ile bitti: {job.source.name} ({job.id})')
    # A crawl pauses itself after repeated listing failures and then waits
    # for a person; one paused for more than a day has probably been missed.
    stuck = CrawlJob.objects.filter(status=CrawlJob.Status.PAUSED, created_at__lt=since).select_related('source')
    for job in stuck:
        lines.append(f'Tarama bir günden uzun süredir duraklatılmış: {job.source.name} ({job.id})')

    # The daily crawl is what keeps the index current; one that has not
    # finished for a day and a half means the scheduler or a site is down.
    from apps.search.adapters import ADAPTER_REGISTRY

    stale_before = timezone.now() - timedelta(hours=settings.CRAWL_DAILY_STALE_HOURS)
    for source in Source.objects.filter(is_active=True, key__in=ADAPTER_REGISTRY).order_by('key'):
        last = (CrawlJob.objects.filter(source=source, kind=CrawlJob.Kind.DAILY, status=CrawlJob.Status.DONE)
                .order_by('-finished_at').values_list('finished_at', flat=True).first())
        if last is None or last < stale_before:
            when = f'{last:%d.%m.%Y %H:%M}' if last else 'hiç'
            lines.append(f'Günlük güncelleme {settings.CRAWL_DAILY_STALE_HOURS} saattir tamamlanmadı: '
                         f'{source.name} (son: {when})')

    sync_errors = UyapBridgeDevice.objects.filter(revoked_at__isnull=True, last_error_at__gte=since).exclude(last_error='')
    if sync_errors.exists():
        reasons = sorted({device.last_error for device in sync_errors})
        lines.append(f'UYAP senkronizasyonu {sync_errors.count()} cihazda hata verdi: ' + ' | '.join(reasons)[:500])

    reports = CitationReport.objects.filter(status=CitationReport.Status.OPEN).count()
    if reports:
        lines.append(f'İncelenmeyi bekleyen hatalı atıf bildirimi: {reports}')

    if settings.EMBEDDINGS_ENABLED:
        # The backlog is worked through every two minutes; documents a day
        # old still without an embedding mean that job is not running.
        backlog = Document.objects.filter(embedding__isnull=True, fetched_at__lt=since).count()
        if backlog:
            lines.append(f'Bir günden eski, embedding bekleyen belge: {backlog}')

    return lines


@shared_task
def send_operations_digest() -> int:
    """Daily, to settings.ADMINS: the problems of the last 24 hours. Sends
    nothing when there are none, so an e-mail always means "look"."""
    problems = operations_problems(timezone.now() - timedelta(days=1))
    if problems and settings.ADMINS:
        mail_admins(
            subject=f'{len(problems)} konu ilgi bekliyor',
            message='Son 24 saat:\n\n' + '\n'.join(f'- {line}' for line in problems)
                    + f'\n\n{settings.FRONTEND_URL}/admin/crawler',
            fail_silently=True,
        )
    return len(problems)
