from django.db import models


class Country(models.Model):
    """Top of the country-pluggable hierarchy (product.md §6.1 / technical.md §3).
    Turkey ships first; a second country is new Source rows, not a schema change."""

    code = models.CharField(max_length=8, primary_key=True)  # e.g. 'TR'
    name = models.CharField(max_length=100)
    locale = models.CharField(max_length=10, default='tr-TR')

    class Meta:
        verbose_name_plural = 'countries'

    def __str__(self):
        return self.name


class SourceType(models.Model):
    """'court_decision' | 'legislation' | 'case_management' (UYAP-like) etc."""

    key = models.SlugField(primary_key=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Source(models.Model):
    """One adapter registration: e.g. Yargıtay for TR/court_decision.
    `adapter_path` is the dotted Python path to the BaseSourceAdapter subclass
    (technical.md §3) that ingestion/search code loads at runtime."""

    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name='sources')
    source_type = models.ForeignKey(SourceType, on_delete=models.CASCADE, related_name='sources')
    key = models.SlugField(unique=True)  # e.g. 'tr-yargitay'
    name = models.CharField(max_length=150)
    adapter_path = models.CharField(max_length=255, blank=True)
    base_url = models.URLField(blank=True)
    config = models.JSONField(default=dict, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.name} ({self.country_id})'
