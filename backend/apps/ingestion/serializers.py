from rest_framework import serializers

from .models import CrawlJob


class CrawlJobSerializer(serializers.ModelSerializer):
    source_key = serializers.CharField(source='source.key', read_only=True)
    source_name = serializers.CharField(source='source.name', read_only=True)
    requested_by_email = serializers.CharField(source='requested_by.email', read_only=True, default='')

    class Meta:
        model = CrawlJob
        fields = [
            'id', 'source', 'source_key', 'source_name', 'mode', 'seed_keywords',
            'max_pages', 'page_size', 'status', 'started_at', 'finished_at',
            'queries_processed', 'documents_created', 'documents_updated',
            'current_status_note', 'error_log', 'created_at', 'requested_by_email',
        ]
        read_only_fields = [
            'id', 'source_key', 'source_name', 'mode', 'status', 'started_at', 'finished_at',
            'queries_processed', 'documents_created', 'documents_updated',
            'current_status_note', 'error_log', 'created_at', 'requested_by_email',
        ]


class CrawlJobCreateSerializer(serializers.ModelSerializer):
    """Separate from CrawlJobSerializer because creation only needs/accepts
    the parameters a user picks (source, keywords, depth) — mode/status/etc.
    are derived, not submitted."""

    class Meta:
        model = CrawlJob
        fields = ['source', 'seed_keywords', 'max_pages', 'page_size']

    def validate_max_pages(self, value):
        return max(1, min(value, 300))

    def validate_page_size(self, value):
        return max(1, min(value, 100))
