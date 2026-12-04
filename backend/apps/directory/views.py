from django.db import models

from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import LawOffice, Lawyer
from .serializers import (
    LawOfficeSerializer,
    LawOfficeSearchSerializer,
    LawyerSerializer,
    LawyerSearchSerializer,
)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def law_office_search(request):
    """Search law offices by city/district/type/query."""
    serializer = LawOfficeSearchSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    d = serializer.validated_data

    qs = LawOffice.objects.all()
    if d.get('city'):
        qs = qs.filter(city__iexact=d['city'])
    if d.get('district'):
        qs = qs.filter(district__iexact=d['district'])
    if d.get('office_type'):
        qs = qs.filter(office_type=d['office_type'])
    if d.get('source_type'):
        qs = qs.filter(source_type=d['source_type'])
    if d.get('is_verified') is not None:
        qs = qs.filter(is_verified=d['is_verified'])
    if d.get('q'):
        qs = qs.filter(
            models.Q(name__icontains=d['q'])
            | models.Q(specialization__icontains=d['q'])
        )
    qs = qs.order_by('city', 'name')[: d.get('limit', 50)]
    return Response(LawOfficeSerializer(qs, many=True).data)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def lawyer_search(request):
    """Search lawyers by city/district/query."""
    serializer = LawyerSearchSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    d = serializer.validated_data

    qs = Lawyer.objects.all()
    if d.get('city'):
        qs = qs.filter(city__iexact=d['city'])
    if d.get('district'):
        qs = qs.filter(district__iexact=d['district'])
    if d.get('source_type'):
        qs = qs.filter(source_type=d['source_type'])
    if d.get('bar_number'):
        qs = qs.filter(bar_number__iexact=d['bar_number'])
    if d.get('is_verified') is not None:
        qs = qs.filter(is_verified=d['is_verified'])
    if d.get('q'):
        qs = qs.filter(
            models.Q(name__icontains=d['q'])
            | models.Q(specialization__icontains=d['q'])
        )
    qs = qs.order_by('city', 'name')[: d.get('limit', 50)]
    return Response(LawyerSerializer(qs, many=True).data)
