from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY

from . import crawler
from .models import CrawlJob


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
def start_incremental_crawls() -> list[str]:
    """Scheduled daily (see CELERY_BEAT_SCHEDULE): keeps every source
    current without anyone starting a crawl by hand.

    - Sources that can be listed by date re-read the last
      CRAWL_INCREMENTAL_LOOKBACK_DAYS days. Courts publish with a delay, so
      "yesterday only" would miss decisions that appear later; documents
      already stored cost one cheap listing row each, not a fetch.
    - The others (AYM, mevzuat.gov.tr) re-read their whole listing and
      fetch only what is new.

    A source that still has an unfinished job is left alone.
    """
    started = []
    today = timezone.localdate()
    for source in Source.objects.filter(is_active=True, key__in=ADAPTER_REGISTRY):
        if crawler.has_active_job(source):
            continue
        adapter_cls = ADAPTER_REGISTRY[source.key]
        if 'day' in adapter_cls.crawl_unit_kinds:
            job = CrawlJob.objects.create(
                source=source, mode=CrawlJob.Mode.DATE_RANGE, page_size=100,
                date_from=today - timedelta(days=settings.CRAWL_INCREMENTAL_LOOKBACK_DAYS), date_to=today,
            )
        else:
            job = CrawlJob.objects.create(source=source, mode=CrawlJob.Mode.FULL, page_size=100)
        crawler.start_job(job)
        started.append(source.key)
    return started
