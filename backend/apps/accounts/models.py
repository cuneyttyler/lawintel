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

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email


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
