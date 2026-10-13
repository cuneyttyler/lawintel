from django.contrib import admin

from .models import CitationLink, Document, DocumentChunk, LegislationArticle


class ChunkInline(admin.TabularInline):
    model = DocumentChunk
    extra = 0
    fields = ['chunk_index', 'text', 'token_count']


class ArticleInline(admin.TabularInline):
    model = LegislationArticle
    extra = 0
    fields = ['article_no', 'text']


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ['title', 'source', 'doc_type', 'court_chamber', 'decision_date', 'esas_no', 'karar_no']
    list_filter = ['source', 'doc_type', 'court_chamber']
    search_fields = ['title', 'full_text', 'esas_no', 'karar_no']
    inlines = [ChunkInline, ArticleInline]


@admin.register(CitationLink)
class CitationLinkAdmin(admin.ModelAdmin):
    list_display = ['from_document', 'to_document', 'to_article', 'citation_text']
