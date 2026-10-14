from celery import shared_task

from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY

from . import crawler


@shared_task(acks_late=True)
def crawl_step(job_id: str, token: str) -> None:
    """One listing page of one crawl job, then queue the next. Late
    acknowledgement means a worker killed mid-page hands the step back to
    the queue; re-running a page is harmless because documents already
    stored are skipped."""
    delay = crawler.run_step(job_id, token)
    if delay is not None:
        crawl_step.apply_async((job_id, token), countdown=delay)


@shared_task
def start_incremental_crawls(thorough: bool = False) -> list[str]:
    """Scheduled twice a day (see CELERY_BEAT_SCHEDULE): the daily job for
    every source, which keeps the index current whether or not a backfill
    is running on it (crawler.start_daily_job). `thorough` is the weekly
    run that reads listings to the end. A source whose previous daily job
    has not finished is left alone."""
    started = []
    for source in Source.objects.filter(is_active=True, key__in=ADAPTER_REGISTRY):
        if crawler.start_daily_job(source, ADAPTER_REGISTRY[source.key], thorough=thorough):
            started.append(source.key)
    return started
