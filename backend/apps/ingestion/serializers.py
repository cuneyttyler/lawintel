from django.utils import timezone
from rest_framework import serializers

from apps.search.adapters import ADAPTER_REGISTRY

from . import crawler
from .models import CrawlJob


class CrawlJobSerializer(serializers.ModelSerializer):
    source_key = serializers.CharField(source='source.key', read_only=True)
    source_name = serializers.CharField(source='source.name', read_only=True)
    requested_by_email = serializers.CharField(source='requested_by.email', read_only=True, default='')
    progress = serializers.SerializerMethodField()

    class Meta:
        model = CrawlJob
        fields = [
            'id', 'source', 'source_key', 'source_name', 'kind', 'mode', 'seed_keywords',
            'max_pages', 'page_size', 'date_from', 'date_to', 'stop_at_known', 'refresh_existing',
            'status', 'started_at', 'finished_at', 'progress',
            'queries_processed', 'documents_created', 'documents_updated', 'documents_skipped',
            'documents_failed', 'consecutive_failures',
            'current_status_note', 'error_log', 'created_at', 'requested_by_email',
        ]
        read_only_fields = fields

    def get_progress(self, obj) -> dict | None:
        """Units finished out of units in total, where that can be known."""
        adapter_cls = ADAPTER_REGISTRY.get(obj.source.key)
        if adapter_cls is None:
            return None
        try:
            total = len(crawler.units_for(obj, adapter_cls()))
        except crawler.CrawlConfigError:
            return None
        return {'units_done': min(int((obj.cursor or {}).get('unit', 0)), total), 'units_total': total}


class CrawlJobCreateSerializer(serializers.ModelSerializer):
    """Separate from CrawlJobSerializer because creation only accepts the
    parameters a person picks; everything else is derived. `mode` may be
    left out, in which case the source's natural mode is used (its full
    listing where one exists, otherwise a keyword crawl)."""

    mode = serializers.ChoiceField(choices=CrawlJob.Mode.choices, required=False)

    class Meta:
        model = CrawlJob
        fields = [
            'source', 'mode', 'seed_keywords', 'max_pages', 'page_size',
            'date_from', 'date_to', 'stop_at_known', 'refresh_existing',
        ]

    def validate_max_pages(self, value):
        return max(1, min(value, 300))

    def validate_page_size(self, value):
        return max(1, min(value, 100))

    def validate(self, attrs):
        source = attrs['source']
        adapter_cls = ADAPTER_REGISTRY.get(source.key)
        if adapter_cls is None or not source.is_active:
            raise serializers.ValidationError({'source': ['Bu kaynak için tarayıcı yok.']})

        mode = attrs.get('mode') or crawler.default_mode_for(adapter_cls)
        if mode not in crawler.supported_modes(adapter_cls):
            raise serializers.ValidationError({'mode': [f'{source.name} bu tarama türünü desteklemiyor.']})
        attrs['mode'] = mode

        if mode == CrawlJob.Mode.DATE_RANGE:
            date_from, date_to = attrs.get('date_from'), attrs.get('date_to')
            if not date_from or not date_to:
                raise serializers.ValidationError({'date_from': ['Tarih aralığı taraması için iki tarih de gerekli.']})
            if date_from > date_to:
                raise serializers.ValidationError({'date_from': ['Başlangıç tarihi bitiş tarihinden sonra olamaz.']})
            if date_to > timezone.localdate():
                raise serializers.ValidationError({'date_to': ['Bitiş tarihi gelecekte olamaz.']})
        elif mode == CrawlJob.Mode.FULL:
            # Optional for a full list: decisions dated before it are not fetched.
            attrs['date_to'] = None
        else:
            attrs['date_from'] = attrs['date_to'] = None
        if mode != CrawlJob.Mode.SEED_KEYWORDS:
            attrs['seed_keywords'] = []

        # A job started by hand is a backfill, and a source has one at a
        # time. The daily job is the scheduler's and runs alongside it.
        if crawler.has_active_job(source, CrawlJob.Kind.BACKFILL):
            raise serializers.ValidationError(
                {'source': ['Bu kaynak için zaten bekleyen, çalışan veya duraklatılmış bir arşiv taraması var.']},
            )
        return attrs
