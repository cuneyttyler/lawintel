from rest_framework import serializers

from .models import CitationLink, Document, LegislationArticle


class DocumentListSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source='source.name', read_only=True)
    source_key = serializers.CharField(source='source.key', read_only=True)
    country = serializers.CharField(source='source.country_id', read_only=True)
    snippet = serializers.SerializerMethodField()
    duplicate_count = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'title', 'doc_type', 'source_name', 'source_key', 'country',
            'court_chamber', 'decision_date', 'esas_no', 'karar_no', 'norm_type',
            'snippet', 'duplicate_count',
        ]

    def get_duplicate_count(self, obj):
        # Set by apps.search.retrieval.dedup_by_content_hash when it ran
        # (product.md §14.3 feedback #2, "seri davalar") — 1 if it didn't
        # (e.g. the detail view, which doesn't dedup).
        return getattr(obj, 'duplicate_count', 1)

    def get_snippet(self, obj):
        query = self.context.get('query', '')
        text = obj.full_text or ''
        if query:
            idx = text.lower().find(query.lower())
            if idx != -1:
                start = max(0, idx - 100)
                return ('…' if start > 0 else '') + text[start:idx + 220] + '…'
        return text[:220] + ('…' if len(text) > 220 else '')


class LegislationArticleSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegislationArticle
        fields = ['id', 'article_no', 'text']


class CitationLinkSerializer(serializers.ModelSerializer):
    to_document_title = serializers.CharField(source='to_document.title', read_only=True)
    to_article_ref = serializers.SerializerMethodField()

    class Meta:
        model = CitationLink
        fields = ['id', 'to_document', 'to_document_title', 'to_article', 'to_article_ref', 'citation_text']

    def get_to_article_ref(self, obj):
        if obj.to_article:
            return f'{obj.to_article.document.title} md.{obj.to_article.article_no}'
        return None


class DocumentDetailSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source='source.name', read_only=True)
    source_key = serializers.CharField(source='source.key', read_only=True)
    country = serializers.CharField(source='source.country_id', read_only=True)
    articles = LegislationArticleSerializer(many=True, read_only=True)
    citations_out = CitationLinkSerializer(many=True, read_only=True)

    class Meta:
        model = Document
        fields = [
            'id', 'title', 'doc_type', 'source_name', 'source_key', 'country', 'url',
            'court_chamber', 'decision_date', 'esas_no', 'karar_no', 'norm_type', 'finality', 'full_text',
            'summary', 'dispute_subject', 'outcome', 'summary_generated_at', 'summary_flags',
            'fetched_at', 'articles', 'citations_out', 'facts', 'quality_issues',
        ]
