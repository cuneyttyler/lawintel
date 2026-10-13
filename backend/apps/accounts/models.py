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
