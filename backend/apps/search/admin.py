
from django.contrib import admin

from .models import SearchMiss


@admin.register(SearchMiss)
class SearchMissAdmin(admin.ModelAdmin):
    list_display = ['query', 'count', 'doc_type', 'last_seen', 'crawled_at']
    list_filter = ['doc_type']
    search_fields = ['query']
    readonly_fields = [f.name for f in SearchMiss._meta.fields]
