import uuid

from django.conf import settings
from django.db import models

from apps.jurisdictions.models import Source


class CrawlJob(models.Model):
    """One ingestion run against a single Source, walked one listing page
    per Celery task (apps.ingestion.crawler).

    Two kinds run side by side. A backfill is started by a person and walks
    back through a source's history until it reaches its start date; it
    ends. A daily job is started by the scheduler and picks up what was
    published recently; there is always another one. A source may have one
    unfinished job of each kind at once, so new decisions keep arriving
    while a long backfill runs. Both share one request rate per site
    (crawler._pace), so running both never doubles the load on a court."""

    class Kind(models.TextChoices):
        BACKFILL = 'backfill', 'Arşiv taraması'
        DAILY = 'daily', 'Günlük güncelleme'

    class Mode(models.TextChoices):
        FULL = 'full', 'Tam liste'
        SEED_KEYWORDS = 'seed_keywords', 'Anahtar kelime taraması'
        DATE_RANGE = 'date_range', 'Tarih aralığı'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Bekliyor'
        RUNNING = 'running', 'Çalışıyor'
        PAUSED = 'paused', 'Duraklatıldı'
        DONE = 'done', 'Tamamlandı'
        CANCELLED = 'cancelled', 'İptal edildi'
        ERROR = 'error', 'Hata'

    # A job in one of these still holds its slot: no second job of the
    # same kind may start for that source.
    ACTIVE_STATUSES = (Status.PENDING, Status.RUNNING, Status.PAUSED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name='crawl_jobs')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BACKFILL)
    mode = models.CharField(max_length=20, choices=Mode.choices)
    seed_keywords = models.JSONField(default=list, blank=True)
    max_pages = models.PositiveIntegerField(default=5)
    page_size = models.PositiveIntegerField(default=20)
    # DATE_RANGE: every decision dated within [date_from, date_to]. FULL:
    # date_from alone, optional, skips decisions dated before it.
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    # FULL crawl of a mevzuat source: which norm_type codes to include.
    # A JSON list of code strings (e.g. ["1", "3", "9"]). Empty or missing
    # means all of the adapter's NORM_TYPE_CODES ("all" behaviour).
    norm_type_codes = models.JSONField(default=list, blank=True)
    # Finish a unit as soon as one of its pages holds nothing new. For
    # newest-first listings this turns a full crawl into a cheap "catch up
    # since last time" run.
    stop_at_known = models.BooleanField(default=False)
    # The gentler form, used by daily runs over listings with no dates:
    # finish a unit after this many pages in a row with nothing new (0 =
    # off). One page of known documents can be a fluke of ordering; three
    # in a row means we have caught up.
    known_pages_to_stop = models.PositiveSmallIntegerField(default=0)
    # Re-fetch documents that are already in the index instead of skipping.
    refresh_existing = models.BooleanField(default=False)
    # Where the crawl is: index into the job's unit list, and the page
    # within that unit. Advanced after every page, so a job stopped for any
    # reason (pause, worker restart, deploy) resumes exactly here.
    cursor = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    queries_processed = models.PositiveIntegerField(default=0)
    documents_created = models.PositiveIntegerField(default=0)
    documents_updated = models.PositiveIntegerField(default=0)
    documents_skipped = models.PositiveIntegerField(default=0)
    documents_failed = models.PositiveIntegerField(default=0)
    # Listing failures in a row; reset by any success. Reaching the limit
    # pauses the job (apps.ingestion.crawler) instead of hammering a site
    # that is down or has started refusing us.
    consecutive_failures = models.PositiveIntegerField(default=0)
    current_status_note = models.CharField(max_length=255, blank=True)
    error_log = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.source_id} [{self.mode}] {self.status}'
