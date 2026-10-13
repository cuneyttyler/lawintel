import uuid

from django.conf import settings
from django.db import models

from apps.uyap.models import CaseFile


class Matter(models.Model):
    """One workspace per client matter (product.md §8.1) — the object
    everything else in this app hangs off of. May originate from a synced
    UYAP dosya (case_file set) or be created manually for pre-litigation/
    advisory work (case_file null)."""

    class Stage(models.TextChoices):
        ON_INCELEME = 'on_inceleme', 'Ön İnceleme'
        DILEKCE_HAZIRLIGI = 'dilekce_hazirligi', 'Dilekçe Hazırlığı'
        DURUSMA_BEKLENIYOR = 'durusma_bekleniyor', 'Duruşma Bekleniyor'
        KARAR = 'karar', 'Karar'
        KAPANIS = 'kapanis', 'Kapanış'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='matters')
    organization = models.ForeignKey(
        'accounts.Organization', null=True, blank=True, on_delete=models.SET_NULL, related_name='matters'
    )
    title = models.CharField(max_length=255)
    stage = models.CharField(max_length=30, choices=Stage.choices, default=Stage.ON_INCELEME)
    case_file = models.ForeignKey(CaseFile, null=True, blank=True, on_delete=models.SET_NULL, related_name='matters')
    client_name = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title


class MatterLink(models.Model):
    """Generic 'attached to this matter' join — a karar/mevzuat document or
    a chat session relevant to the matter, surfaced together in the matter
    workspace (product.md §8.1)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name='links')
    document = models.ForeignKey(
        'documents.Document', null=True, blank=True, on_delete=models.CASCADE, related_name='+'
    )
    chat_session = models.ForeignKey(
        'rag.ChatSession', null=True, blank=True, on_delete=models.CASCADE, related_name='+'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(document__isnull=False, chat_session__isnull=True)
                    | models.Q(document__isnull=True, chat_session__isnull=False)
                ),
                name='matterlink_exactly_one_target',
            )
        ]


class Folder(models.Model):
    """Kütüphane folder (product.md §8.2). `shared_with_org` is the
    Enterprise-tier firm-shared library — not enforced anywhere yet beyond
    the flag (technical.md §11 notes org-scoping isn't wired up)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='folders')
    organization = models.ForeignKey(
        'accounts.Organization', null=True, blank=True, on_delete=models.SET_NULL, related_name='folders'
    )
    name = models.CharField(max_length=255)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')
    shared_with_org = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class LibraryItem(models.Model):
    """A saved karar/mevzuat with a personal note and tags. `folder` is
    optional — an item can be saved before being filed anywhere, matching
    the 'save for later' pattern of every bookmarking tool."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='library_items')
    folder = models.ForeignKey(Folder, null=True, blank=True, on_delete=models.SET_NULL, related_name='items')
    document = models.ForeignKey('documents.Document', on_delete=models.CASCADE, related_name='library_items')
    note = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('owner', 'document')
        ordering = ['-created_at']


class DeadlineRule(models.Model):
    """A small, named lookup table of common statutory periods — NOT a
    general rules engine. product.md §12 flags this as needing review by a
    Turkish civil-procedure specialist before it ships as anything beyond a
    'helpful reminder'; every period here is a commonly-cited default that
    can have exceptions the rule doesn't encode. Never surfaced without the
    disclaimer enforced at the API/UI layer, not just in this docstring."""

    key = models.SlugField(primary_key=True)
    name = models.CharField(max_length=255)
    base_event = models.CharField(max_length=255)  # e.g. "Tebliğ Tarihi"
    offset_days = models.PositiveIntegerField()
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Deadline(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Bekliyor'
        DONE = 'done', 'Tamamlandı'
        DISMISSED = 'dismissed', 'İptal'

    class Source(models.TextChoices):
        AUTO = 'auto', 'Otomatik (UYAP)'
        RULE = 'rule', 'Kural Bazlı Hesaplama'
        MANUAL = 'manual', 'Manuel'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='deadlines')
    matter = models.ForeignKey(Matter, null=True, blank=True, on_delete=models.CASCADE, related_name='deadlines')
    title = models.CharField(max_length=255)
    due_date = models.DateField()
    rule = models.ForeignKey(DeadlineRule, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    # Set on the task created for a synced UYAP hearing (source=AUTO). The
    # task follows its hearing: rescheduled when the hearing is, removed
    # when UYAP no longer lists it.
    hearing = models.OneToOneField(
        'uyap.CaseHearing', null=True, blank=True, on_delete=models.CASCADE, related_name='deadline',
    )
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    reminder_offsets = models.JSONField(default=list, blank=True)  # days-before, e.g. [30, 7, 1]
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['due_date']


class PetitionTemplate(models.Model):
    """Dilekçe otomasyonu template (product.md §8.4). `body_template` uses
    `{{merge_field}}` placeholders; `merge_fields` documents what's expected
    so the frontend can render a form without parsing the template text."""

    key = models.SlugField(primary_key=True)
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=100, blank=True)
    body_template = models.TextField()
    merge_fields = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.title


class FeeCalculation(models.Model):
    """History of a Hesaplama Araçları run (product.md §8.6). The
    calculation itself is a pure function (apps/practice/calculators.py);
    this just persists what a user ran and got, for their own reference."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fee_calculations')
    calculator_key = models.CharField(max_length=50)
    inputs = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
