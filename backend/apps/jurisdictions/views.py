from rest_framework import permissions, viewsets

from .models import Country, Source
from .serializers import CountrySerializer, SourceSerializer


class CountryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    queryset = Country.objects.all()
    serializer_class = CountrySerializer
    pagination_class = None


class SourceViewSet(viewsets.ReadOnlyModelViewSet):
    """Exposes the active source registry so the frontend can render
    per-source filter chips and 'last updated' freshness (product.md §6)."""

    permission_classes = [permissions.IsAuthenticated]
    queryset = Source.objects.filter(is_active=True).select_related('country', 'source_type')
    serializer_class = SourceSerializer
    pagination_class = None
