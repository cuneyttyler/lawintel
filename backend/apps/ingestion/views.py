from django.conf import settings
from django.db.models import Count, Max, Min, Q
from django.utils import timezone
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY
from apps.search.models import SearchMiss
from apps.search.text import normalize_turkish

from . import crawler
from .models import CrawlJob
from .serializers import CrawlJobCreateSerializer, CrawlJobSerializer


class CrawlJobViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet,
):
    """The admin panel's crawler tab (product.md §14.1). A job cannot be
    edited or deleted — it is running, stopped, or history — but it can be
    paused, resumed and cancelled through the actions below."""

    permission_classes = [permissions.IsAdminUser]
    queryset = CrawlJob.objects.select_related('source', 'requested_by')

    def get_serializer_class(self):
        if self.action == 'create':
            return CrawlJobCreateSerializer
        return CrawlJobSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = serializer.save(requested_by=request.user)
        if job.seed_keywords:
            # These misses are now being acted on; drop them from the list.
            SearchMiss.objects.filter(
                normalized_query__in=[' '.join(normalize_turkish(k).split()) for k in job.seed_keywords],
            ).update(crawled_at=timezone.now())
        crawler.start_job(job)
        # Re-serialize with the full (read) serializer so the frontend gets
        # status/timestamps back immediately, not just what it submitted.
        return Response(CrawlJobSerializer(job).data, status=status.HTTP_201_CREATED)

    def _control(self, operation, refusal: str):
        job = self.get_object()
        if not operation(job):
            return Response({'detail': refusal}, status=status.HTTP_409_CONFLICT)
        job.refresh_from_db()
        return Response(CrawlJobSerializer(job).data)

    @action(detail=True, methods=['post'])
    def pause(self, request, pk=None):
        return self._control(crawler.pause_job, 'Yalnızca bekleyen veya çalışan bir tarama duraklatılabilir.')

    @action(detail=True, methods=['post'])
    def resume(self, request, pk=None):
        return self._control(crawler.resume_job, 'Yalnızca duraklatılmış bir tarama sürdürülebilir.')

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        return self._control(crawler.cancel_job, 'Bu tarama zaten sona ermiş.')

    @action(detail=False, methods=['post'])
    def run_daily(self, request):
        """POST {source}: the source's daily update now, instead of at the
        next scheduled time. 409 while its previous daily run is unfinished."""
        source = Source.objects.filter(id=request.data.get('source'), is_active=True).first()
        adapter_cls = ADAPTER_REGISTRY.get(source.key) if source else None
        if adapter_cls is None:
            return Response({'source': ['Bu kaynak için tarayıcı yok.']}, status=status.HTTP_400_BAD_REQUEST)
        job = crawler.start_daily_job(source, adapter_cls)
        if job is None:
            return Response({'detail': 'Bu kaynağın günlük güncellemesi zaten çalışıyor.'}, status=status.HTTP_409_CONFLICT)
        job.requested_by = request.user
        job.save(update_fields=['requested_by'])
        return Response(CrawlJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def default_keywords(self, request):
        return Response({'keywords': crawler.DEFAULT_SEED_KEYWORDS})

    @action(detail=False, methods=['get'])
    def missed_searches(self, request):
        """Queries users ran that our index had nothing for and that no
        keyword crawl has been started for yet, most frequent first — the
        natural seed list for the next keyword crawl."""
        misses = SearchMiss.objects.filter(crawled_at__isnull=True)[:100]
        return Response({'searches': [
            {'query': m.query, 'count': m.count, 'last_seen': m.last_seen} for m in misses
        ]})


class CoverageView(APIView):
    """What the corpus holds, per source: how many documents, over what
    dates, how fresh, and how much of it is still waiting for an embedding.
    The admin panel's answer to "how complete are we?"."""

    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        stats = {
            row['source_id']: row
            for row in Document.objects.values('source_id').annotate(
                documents=Count('id'),
                without_embedding=Count('id', filter=Q(embedding__isnull=True)),
                earliest=Min('decision_date'),
                latest=Max('decision_date'),
                chambers=Count('court_chamber', distinct=True, filter=~Q(court_chamber='')),
                # Where the text contradicted the source's listing, or no date could be found anywhere.
                listing_mismatches=Count('id', filter=Q(quality_issues__icontains='listing_')),
                without_date=Count('id', filter=Q(doc_type='decision', decision_date__isnull=True)),
                last_added=Max('fetched_at'),
            )
        }
        sources = []
        for source in Source.objects.filter(is_active=True).select_related('source_type').order_by('key'):
            row = stats.get(source.id, {})
            adapter_cls = ADAPTER_REGISTRY.get(source.key)
            jobs = CrawlJob.objects.filter(source=source)
            unfinished = jobs.filter(status__in=CrawlJob.ACTIVE_STATUSES)
            active = unfinished.filter(kind=CrawlJob.Kind.BACKFILL).first()
            daily_active = unfinished.filter(kind=CrawlJob.Kind.DAILY).first()
            last_done = jobs.filter(status=CrawlJob.Status.DONE, kind=CrawlJob.Kind.BACKFILL).order_by('-finished_at').first()
            last_daily = jobs.filter(status=CrawlJob.Status.DONE, kind=CrawlJob.Kind.DAILY).order_by('-finished_at').first()
            latest_daily = jobs.filter(kind=CrawlJob.Kind.DAILY).order_by('-created_at').first()
            sources.append({
                'id': source.id,
                'key': source.key,
                'name': source.name,
                'source_type': source.source_type_id,
                'crawl_modes': crawler.supported_modes(adapter_cls) if adapter_cls else [],
                # Mevzuat norm types the admin can pick from for a full crawl
                # (code -> human label); empty for non-mevzuat sources.
                'norm_type_choices': crawler.norm_type_choices(adapter_cls),
                'documents': row.get('documents', 0),
                'without_embedding': row.get('without_embedding', 0),
                'earliest_decision': row.get('earliest'),
                'latest_decision': row.get('latest'),
                'chambers': row.get('chambers', 0),
                'listing_mismatches': row.get('listing_mismatches', 0),
                'without_date': row.get('without_date', 0),
                'last_document_added': row.get('last_added'),
                'last_synced_at': source.last_synced_at,
                'last_completed_crawl': last_done.finished_at if last_done else None,
                # The unfinished backfill: what blocks starting another.
                'active_job': str(active.id) if active else None,
                'daily_job': str(daily_active.id) if daily_active else None,
                'last_daily_run': last_daily.finished_at if last_daily else None,
                # The most recent daily job whatever became of it, for its outcome.
                'latest_daily': {
                    'status': latest_daily.status, 'created_at': latest_daily.created_at,
                    'documents_created': latest_daily.documents_created,
                } if latest_daily else None,
                # How this source's daily update reads it.
                'daily_by_date': bool(adapter_cls) and 'day' in adapter_cls.crawl_unit_kinds,
                'failed_jobs': jobs.filter(status=CrawlJob.Status.ERROR).count(),
            })
        return Response({
            # What the daily update does, for the admin screen to describe it.
            'daily': {
                'times': ['03:00', '15:00'],   # CELERY_BEAT_SCHEDULE, daily-crawl-*
                'lookback_days': settings.CRAWL_INCREMENTAL_LOOKBACK_DAYS,
                'known_pages': settings.CRAWL_DAILY_KNOWN_PAGES,
                'thorough_day': 'Pazar',
            },
            'total_documents': sum(s['documents'] for s in sources),
            'total_without_embedding': sum(s['without_embedding'] for s in sources),
            'sources': sources,
        })
