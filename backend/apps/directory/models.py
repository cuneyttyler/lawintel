"""Lawyer and law office directory models (product.md §9).

Stores law offices (hukuk büroları) and individual lawyers (avukatlar)
imported from public sources (Google Places, Apollo.io, Proxycurl, manual)
so users can find legal counsel by city/district/specialization.
"""

import uuid

from django.conf import settings
from django.db import models


class LawOffice(models.Model):
    """A law firm / hukuk bürosu (may also be a solo practitioner listed
    as an office). Populated by import commands and manual entry."""

    class OfficeType(models.TextChoices):
        LAW_OFFICE = 'law_office', 'Hukuk Bürosu'
        LAWYER_SOLO = 'lawyer_solo', 'Tek Kişilik Büro'
        BAR_ASSOCIATION = 'bar_association', 'Baro'
        GOVERNMENT = 'government', 'Devlet Kurumu'

    class SourceType(models.TextChoices):
        GOOGLE_PLACES = 'google_places', 'Google Places'
        APOLLO = 'apollo', 'Apollo.io'
        PROXYCURL = 'proxycurl', 'Proxycurl / Bright Data'
        MANUAL = 'manual', 'Manuel Giriş'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, db_index=True)
    office_type = models.CharField(max_length=20, choices=OfficeType.choices, default=OfficeType.LAW_OFFICE)
    source_type = models.CharField(max_length=20, choices=SourceType.choices, default=SourceType.MANUAL)

    # Contact
    email = models.EmailField(blank=True, db_index=True)
    phone = models.CharField(max_length=50, blank=True)
    website = models.URLField(blank=True)
    source_url = models.URLField(blank=True)  # where the record was found

    # Location
    city = models.CharField(max_length=100, db_index=True)  # e.g. İstanbul
    district = models.CharField(max_length=100, blank=True, db_index=True)  # e.g. Kadıköy
    address = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    # Metadata
    specialization = models.CharField(max_length=200, blank=True)  # free-text, comma-separated
    bar_number = models.CharField(max_length=50, blank=True)  # for lawyer-solo
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['city', 'district', 'name']
        indexes = [
            models.Index(fields=['city', 'district']),
            models.Index(fields=['office_type', 'city']),
            models.Index(fields=['source_type']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'city', 'source_type'],
                name='directory_lawoffice_unique_name_city_source',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.city})'


class Lawyer(models.Model):
    """An individual lawyer (avukat). May belong to a LawOffice or be solo."""

    class SourceType(models.TextChoices):
        GOOGLE_PLACES = 'google_places', 'Google Places'
        APOLLO = 'apollo', 'Apollo.io'
        PROXYCURL = 'proxycurl', 'Proxycurl / Bright Data'
        MANUAL = 'manual', 'Manuel Giriş'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, db_index=True)
    office = models.ForeignKey(
        LawOffice, null=True, blank=True, on_delete=models.SET_NULL, related_name='lawyers'
    )
    source_type = models.CharField(max_length=20, choices=SourceType.choices, default=SourceType.MANUAL)

    # Contact
    email = models.EmailField(blank=True, db_index=True)
    phone = models.CharField(max_length=50, blank=True)
    linkedin_url = models.URLField(blank=True)
    source_url = models.URLField(blank=True)

    # Location / practice
    city = models.CharField(max_length=100, db_index=True)
    district = models.CharField(max_length=100, blank=True, db_index=True)
    address = models.TextField(blank=True)
    specialization = models.CharField(max_length=200, blank=True)  # e.g. "İcra, Aile Hukuku"
    bar_number = models.CharField(max_length=50, blank=True)  # Türkiye Barosu no
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['city', 'district', 'name']
        indexes = [
            models.Index(fields=['city', 'district']),
            models.Index(fields=['office']),
            models.Index(fields=['bar_number']),
            models.Index(fields=['source_type']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'city', 'source_type'],
                name='directory_lawyer_unique_name_city_source',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.city})'
