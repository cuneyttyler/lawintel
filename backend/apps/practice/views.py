import uuid
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.throttling import AddressThrottle
from apps.rag.models import ChatSession

from . import calculators
from .calculators import Bracket
from .models import Deadline, DeadlineRule, FeeCalculation, Folder, LibraryItem, Matter, MatterLink, PetitionTemplate
from .serializers import (
    DeadlineRuleSerializer,
    DeadlineSerializer,
    FolderSerializer,
    LibraryItemSerializer,
    MatterDetailSerializer,
    MatterLinkSerializer,
    MatterSerializer,
    PetitionTemplateSerializer,
)


class MatterViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MatterSerializer

    def get_queryset(self):
        return Matter.objects.filter(owner=self.request.user)

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return MatterDetailSerializer
        return super().get_serializer_class()

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @action(detail=True, methods=['post'])
    def merge(self, request, pk=None):
        """Folds this matter into another of the user's matters and deletes
        it. For the matter created automatically when a UYAP dosya is first
        synced, when the lawyer already keeps a matter for that case: the
        dosya, tasks, linked decisions, chats and notes all move across."""
        source = self.get_object()
        target = Matter.objects.filter(owner=request.user, id=request.data.get('into') or None).first() \
            if _is_uuid(request.data.get('into')) else None
        if target is None or target.id == source.id:
            return Response({'into': ['Geçersiz değer - obje bulunamadı.']}, status=400)
        if source.case_file_id and target.case_file_id and source.case_file_id != target.case_file_id:
            return Response({'into': ['Hedef dosya zaten başka bir UYAP dosyasına bağlı.']}, status=400)

        with transaction.atomic():
            if source.case_file_id and not target.case_file_id:
                target.case_file_id = source.case_file_id
            if source.notes.strip():
                target.notes = f'{target.notes}\n\n{source.notes}'.strip()
            if not target.client_name:
                target.client_name = source.client_name
            target.save()

            source.deadlines.update(matter=target)
            already_linked = set(target.links.exclude(document=None).values_list('document_id', flat=True))
            source.links.exclude(document_id__in=already_linked).update(matter=target)
            ChatSession.objects.filter(scope_matter=source).update(scope_matter=target)
            source.delete()   # takes any duplicate links with it
        return Response(MatterDetailSerializer(target, context=self.get_serializer_context()).data)


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
    except (ValueError, TypeError):
        return False
    return True


class MatterLinkViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MatterLinkSerializer

    def get_queryset(self):
        return MatterLink.objects.filter(matter__owner=self.request.user).order_by('-created_at')


class FolderViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FolderSerializer

    def get_queryset(self):
        return Folder.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LibraryItemViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LibraryItemSerializer

    def get_queryset(self):
        qs = LibraryItem.objects.filter(owner=self.request.user).select_related('document', 'document__source')
        folder_id = self.request.query_params.get('folder')
        if folder_id:
            qs = qs.filter(folder_id=folder_id)
        return qs

    def create(self, request, *args, **kwargs):
        # Saving a document that is already in the library returns the
        # existing item instead of failing on the (owner, document)
        # uniqueness constraint — "save" is naturally idempotent, and the
        # serializer cannot validate that constraint itself because `owner`
        # is not one of its fields.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        existing = LibraryItem.objects.filter(
            owner=request.user, document=serializer.validated_data['document'],
        ).first()
        if existing is not None:
            return Response(self.get_serializer(existing).data, status=200)
        serializer.save(owner=request.user)
        return Response(serializer.data, status=201)


class DeadlineRuleViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DeadlineRuleSerializer
    queryset = DeadlineRule.objects.all()
    pagination_class = None


class DeadlineViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DeadlineSerializer

    def get_queryset(self):
        qs = Deadline.objects.filter(owner=self.request.user).select_related('rule')
        matter_id = self.request.query_params.get('matter')
        if matter_id:
            qs = qs.filter(matter_id=matter_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, source=Deadline.Source.MANUAL)

    @action(detail=False, methods=['post'], url_path='from-rule')
    def from_rule(self, request):
        """Compute a due_date from a DeadlineRule + a base event date
        (product.md §8.3). Always source='rule', never presented as
        authoritative — see calculators.py's docstring for why."""

        rule_key = request.data.get('rule_key')
        base_date_str = request.data.get('base_date')
        matter_id = request.data.get('matter')
        if not rule_key or not base_date_str:
            return Response({'detail': 'rule_key ve base_date zorunludur.'}, status=400)

        try:
            rule = DeadlineRule.objects.get(key=rule_key)
        except DeadlineRule.DoesNotExist:
            return Response({'detail': 'Bilinmeyen kural.'}, status=404)

        try:
            base_date = datetime.strptime(base_date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response({'detail': 'base_date, YYYY-MM-DD formatında olmalıdır.'}, status=400)

        if matter_id:
            try:
                owns_matter = Matter.objects.filter(id=matter_id, owner=request.user).exists()
            except (ValidationError, ValueError):
                owns_matter = False
            if not owns_matter:
                return Response({'matter': ['Geçersiz değer - obje bulunamadı.']}, status=400)

        due_date = base_date + timedelta(days=rule.offset_days)
        deadline = Deadline.objects.create(
            owner=request.user, matter_id=matter_id or None, title=request.data.get('title') or rule.name,
            due_date=due_date, rule=rule, source=Deadline.Source.RULE,
            reminder_offsets=request.data.get('reminder_offsets') or [30, 7, 1],
        )
        return Response(DeadlineSerializer(deadline).data, status=201)


class PetitionTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PetitionTemplateSerializer
    queryset = PetitionTemplate.objects.all()
    lookup_field = 'key'
    pagination_class = None

    @action(detail=True, methods=['post'])
    def render(self, request, key=None):
        template = self.get_object()
        values = request.data.get('values') or {}
        rendered = template.body_template
        for field in template.merge_fields:
            rendered = rendered.replace(f'{{{{{field}}}}}', str(values.get(field, f'[{field}]')))
        return Response({'rendered': rendered})


class CalculatorView(APIView):
    """POST /api/v1/practice/calculators/<key>/ — runs a pure calculator
    (calculators.py). Open to visitors without an account, so the public
    site can offer the calculators; a signed-in user's run is also saved as
    a FeeCalculation record."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [AddressThrottle]
    throttle_scope = 'public'

    def post(self, request, key):
        fn = calculators.CALCULATORS.get(key)
        if fn is None:
            return Response({'detail': 'Bilinmeyen hesaplayıcı.'}, status=404)

        inputs = dict(request.data)
        try:
            if key == 'nispi_vekalet_ucreti':
                brackets_raw = inputs.get('brackets')
                brackets = (
                    [Bracket(**b) for b in brackets_raw] if brackets_raw else None
                )
                result = fn(float(inputs['dava_degeri']), brackets)
            elif key == 'yasal_faiz':
                result = fn(
                    float(inputs['principal']), float(inputs['annual_rate_percent']),
                    datetime.strptime(inputs['start_date'], '%Y-%m-%d').date(),
                    datetime.strptime(inputs['end_date'], '%Y-%m-%d').date(),
                )
            elif key == 'icra_harci':
                result = fn(float(inputs['tutar']), float(inputs['rate_percent']))
            else:
                return Response({'detail': 'Bilinmeyen hesaplayıcı.'}, status=404)
        except (KeyError, ValueError, TypeError) as exc:
            return Response({'detail': f'Geçersiz girdi: {exc}'}, status=400)

        if request.user.is_authenticated:
            FeeCalculation.objects.create(owner=request.user, calculator_key=key, inputs=inputs, result=result)
        return Response(result)
