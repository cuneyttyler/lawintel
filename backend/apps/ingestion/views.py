from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .crawler import DEFAULT_SEED_KEYWORDS, start_crawl_job_async
from .models import CrawlJob
from .serializers import CrawlJobCreateSerializer, CrawlJobSerializer

_AYM_KEY = 'tr-aym'


class CrawlJobViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet,
):
    """The frontend admin panel's crawler tab (product.md §14.1) — replaces
    the Django-admin-only crawler page with a real API so the same crawler
    is reachable from the app itself (frontend port), not just :5001/admin/.
    No update/delete: a job is either running or it's history, nothing to
    edit after the fact."""

    permission_classes = [permissions.IsAdminUser]
    queryset = CrawlJob.objects.select_related('source', 'requested_by')

    def get_serializer_class(self):
        if self.action == 'create':
            return CrawlJobCreateSerializer
        return CrawlJobSerializer

    def perform_create(self, serializer):
        source = serializer.validated_data['source']
        is_aym = source.key == _AYM_KEY
        seed_keywords = [] if is_aym else serializer.validated_data.get('seed_keywords') or []
        job = serializer.save(
            mode=CrawlJob.Mode.FULL if is_aym else CrawlJob.Mode.SEED_KEYWORDS,
            seed_keywords=seed_keywords,
            requested_by=self.request.user,
        )
        start_crawl_job_async(job.id)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        # Re-serialize with the full (read) serializer so the frontend gets
        # status/timestamps back immediately, not just what it submitted.
        return Response(CrawlJobSerializer(serializer.instance).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def default_keywords(self, request):
        return Response({'keywords': DEFAULT_SEED_KEYWORDS})
