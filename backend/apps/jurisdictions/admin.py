from django.contrib import admin

from .models import Country, Source, SourceType


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'locale']


@admin.register(SourceType)
class SourceTypeAdmin(admin.ModelAdmin):
    list_display = ['key', 'name']


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ['key', 'name', 'country', 'source_type', 'is_active', 'last_synced_at']
    list_filter = ['country', 'source_type', 'is_active']
