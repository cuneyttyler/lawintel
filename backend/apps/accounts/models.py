import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class Organization(models.Model):
    """A firm / enterprise tenant. Case data (Phase 2) is isolated per-organization."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    """Custom user: email-based, carries subscription tier and response mode
    per product.md §3 (citizen / solo-small-firm / enterprise, same engine)."""

    class Tier(models.TextChoices):
        FREE = 'free', 'Free'
        PRO = 'pro', 'Pro'
        ENTERPRISE = 'enterprise', 'Enterprise'

    class ResponseMode(models.TextChoices):
        PLAIN = 'plain', 'Plain language'
        PROFESSIONAL = 'professional', 'Professional / citation-dense'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    organization = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.SET_NULL, related_name='members'
    )
    tier = models.CharField(max_length=20, choices=Tier.choices, default=Tier.FREE)
    default_response_mode = models.CharField(
        max_length=20, choices=ResponseMode.choices, default=ResponseMode.PLAIN
    )
    # Set when the user opens the link sent to their address.
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # When the terms of use and the KVKK notice were accepted, and which
    # version of them (settings.TERMS_VERSION at the time).
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    terms_version = models.CharField(max_length=30, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email


class UsageCounter(models.Model):
    """How many times a user has used one metered feature in one calendar
    month (apps.accounts.plans). A new month is simply a new row."""

    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='usage')
    period_start = models.DateField()   # the first day of the month
    kind = models.CharField(max_length=30)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'period_start', 'kind'], name='usage_one_row_per_user_month_kind'),
        ]

    def __str__(self):
        return f'{self.user} {self.period_start:%Y-%m} {self.kind}: {self.count}'


class AnonymousUsage(models.Model):
    """The same count as UsageCounter, for visitors who are not signed in:
    kept per client address and calendar month (apps.accounts.plans)."""

    ident = models.CharField(max_length=64)   # the client's IP address
    period_start = models.DateField()
    kind = models.CharField(max_length=30)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['ident', 'period_start', 'kind'], name='anon_usage_one_row_per_ident_month_kind'),
        ]

    def __str__(self):
        return f'{self.ident} {self.period_start:%Y-%m} {self.kind}: {self.count}'


class Notification(models.Model):
    """Something the user should know happened while they were not looking:
    a new document in a synced file, a rescheduled hearing, a sync that has
    stopped working. Shown in the app; e-mail delivery is separate."""

    class Kind(models.TextChoices):
        NEW_DOCUMENT = 'new_document', 'Yeni evrak'
        HEARING = 'hearing', 'Duruşma'
        SYNC_PROBLEM = 'sync_problem', 'Senkronizasyon sorunu'
        DEADLINE = 'deadline', 'Süre hatırlatması'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=30, choices=Kind.choices)
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)
    # An in-app path to open, e.g. "/dosyalarim/<matter id>".
    link = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class WebActivityDaily(models.Model):
    """Per-day counters of web interactions, shown in the admin panel's Kullanım tab."""

    class Kind(models.TextChoices):
        ACCESS = 'access', 'Web erişimi'
        SEARCH = 'search', 'Arama'
        CHAT = 'chat', 'AI sohbet'

    date = models.DateField(db_index=True)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['date', 'kind'], name='uniq_web_activity_date_kind'),
        ]
        ordering = ['-date', 'kind']

    def __str__(self):
        return f'{self.date} {self.kind}={self.count}'
