import uuid

from django.conf import settings
from django.db import models

from apps.jurisdictions.models import Source


class CrawlJob(models.Model):
    """One bulk-ingestion run against a single Source (product.md §14.1),
    triggered from the admin crawler page (apps/ingestion/admin.py). Runs in
    a background thread, not a task queue — acceptable at the data volume
    this product needs before a real queue becomes worth the infra cost."""

    class Mode(models.TextChoices):
        FULL = 'full', 'Tam arşiv (yalnızca AYM)'
        SEED_KEYWORDS = 'seed_keywords', 'Anahtar kelime taraması'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Bekliyor'
        RUNNING = 'running', 'Çalışıyor'
        DONE = 'done', 'Tamamlandı'
        ERROR = 'error', 'Hata'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name='crawl_jobs')
    mode = models.CharField(max_length=20, choices=Mode.choices)
    seed_keywords = models.JSONField(default=list, blank=True)
    max_pages = models.PositiveIntegerField(default=5)
    page_size = models.PositiveIntegerField(default=20)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    queries_processed = models.PositiveIntegerField(default=0)
    documents_created = models.PositiveIntegerField(default=0)
    documents_updated = models.PositiveIntegerField(default=0)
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
