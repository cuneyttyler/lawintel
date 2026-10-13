import hashlib
import secrets
import uuid

from django.conf import settings
from django.db import models


class UyapBridgeDevice(models.Model):
    """A paired browser extension (technical.md §12.1). The raw token is
    shown to the user exactly once at creation and never stored — only its
    hash, the same posture as an API key. Carries no UYAP credentials at all;
    it authenticates *the extension* to *our* backend as this user's sync
    device, nothing more."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='uyap_devices')
    name = models.CharField(max_length=100, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Last time the extension reached us at all, whatever the outcome.
    last_sync_at = models.DateTimeField(null=True, blank=True)
    # Last time a sync call stored data without error.
    last_success_at = models.DateTimeField(null=True, blank=True)
    # What went wrong most recently, as reported by the extension (UYAP
    # changed, the session expired, ...). Cleared by the next success.
    last_error = models.CharField(max_length=500, blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode()).hexdigest()

    @classmethod
    def issue(cls, owner, name: str = ''):
        raw_token = secrets.token_urlsafe(32)
        device = cls.objects.create(owner=owner, name=name, token_hash=cls.hash_token(raw_token))
        return device, raw_token

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def __str__(self):
        return self.name or str(self.id)


class CaseFile(models.Model):
    """A UYAP dosya, synced read-only by the browser extension
    (technical.md §12.3). Upserted by uyap_dosya_no — idempotent so the
    extension can just re-push everything it sees without its own diffing."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='case_files')
    uyap_dosya_no = models.CharField(max_length=100)
    mahkeme = models.CharField(max_length=255, blank=True)
    dosya_turu = models.CharField(max_length=100, blank=True)
    taraflar = models.JSONField(default=list, blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('owner', 'uyap_dosya_no')
        ordering = ['-last_synced_at']

    def __str__(self):
        return f'{self.uyap_dosya_no} ({self.mahkeme})'


class CaseHearing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case_file = models.ForeignKey(CaseFile, on_delete=models.CASCADE, related_name='hearings')
    # UYAP's own id for the hearing, when the extension can supply one. It
    # is what lets a rescheduled hearing be recognised as the same hearing
    # with a new date rather than one hearing removed and another added.
    uyap_hearing_id = models.CharField(max_length=100, blank=True)
    hearing_date = models.DateTimeField()
    note = models.CharField(max_length=255, blank=True)
    source = models.CharField(max_length=20, default='uyap')  # 'uyap' | 'manual'

    class Meta:
        ordering = ['hearing_date']


class CaseEvent(models.Model):
    """One line of a dosya's safahat (procedural history): what happened
    and when. Replaced wholesale on each sync — UYAP is the record, and
    its history lines carry no stable id to match on."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case_file = models.ForeignKey(CaseFile, on_delete=models.CASCADE, related_name='events')
    event_date = models.DateTimeField(null=True, blank=True)
    description = models.CharField(max_length=500)

    class Meta:
        ordering = ['-event_date']

    def __str__(self):
        return self.description


class CaseDocumentSync(models.Model):
    """A synced evrak. `full_text` is used directly as RAG context — no
    separate chunk/embedding step exists yet for ANY document in this app
    (technical.md §13), so this doesn't need one either; it's read the same
    way apps.documents.Document.full_text is read today."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case_file = models.ForeignKey(CaseFile, on_delete=models.CASCADE, related_name='synced_documents')
    uyap_evrak_id = models.CharField(max_length=100)
    title = models.CharField(max_length=500, blank=True)
    full_text = models.TextField(blank=True)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('case_file', 'uyap_evrak_id')
        ordering = ['-fetched_at']

    def __str__(self):
        return self.title or self.uyap_evrak_id
