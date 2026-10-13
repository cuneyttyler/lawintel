from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .authentication import DeviceTokenAuthentication
from .models import CaseDocumentSync, CaseFile, CaseHearing, UyapBridgeDevice
from .serializers import CaseFileSerializer, UyapBridgeDeviceSerializer


class UyapBridgeDeviceViewSet(viewsets.ModelViewSet):
    """Device pairing (technical.md §12.1) — normal JWT-authenticated user
    action, managed from Ayarlar → UYAP Bağlantısı. The raw token is only
    ever present in the `create` response; every other view of a device
    shows metadata only."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UyapBridgeDeviceSerializer
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        # Revoked devices stay in the table (their token hash must keep
        # failing authentication) but are gone as far as the user is
        # concerned — listing them would bring a just-revoked device back
        # on the next page load.
        return UyapBridgeDevice.objects.filter(
            owner=self.request.user, revoked_at__isnull=True,
        ).order_by('-created_at')

    def create(self, request, *args, **kwargs):
        device, raw_token = UyapBridgeDevice.issue(owner=request.user, name=request.data.get('name', ''))
        data = UyapBridgeDeviceSerializer(device).data
        data['token'] = raw_token
        return Response(data, status=201)

    def destroy(self, request, *args, **kwargs):
        device = self.get_object()
        device.revoked_at = timezone.now()
        device.save(update_fields=['revoked_at'])
        return Response(status=204)


class CaseFileViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only view of synced dosyalar, for the app's own UI (e.g. linking
    a Matter to a CaseFile) — normal JWT auth."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CaseFileSerializer

    def get_queryset(self):
        return CaseFile.objects.filter(owner=self.request.user).prefetch_related('hearings', 'synced_documents')


class SyncCaseFilesView(APIView):
    """POST /api/v1/uyap/sync/case-files/ — the extension's main sync call.
    Device-token authenticated only (technical.md §12.3); idempotent upsert
    keyed by uyap_dosya_no so the extension can just re-push everything it
    sees on every page load with no diffing logic of its own."""

    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        dosyalar = request.data.get('dosyalar') or []
        synced_ids = []
        for item in dosyalar:
            dosya_no = item.get('uyap_dosya_no')
            if not dosya_no:
                continue
            case_file, _ = CaseFile.objects.update_or_create(
                owner=request.user, uyap_dosya_no=dosya_no,
                defaults={
                    'mahkeme': item.get('mahkeme', ''),
                    'dosya_turu': item.get('dosya_turu', ''),
                    'taraflar': item.get('taraflar', []),
                    'raw_payload': item.get('raw_payload', {}),
                },
            )
            synced_ids.append(str(case_file.id))
        return Response({'synced': len(synced_ids), 'case_file_ids': synced_ids}, status=200)


class SyncCaseHearingsView(APIView):
    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, case_file_id):
        case_file = get_object_or_404(CaseFile, id=case_file_id, owner=request.user)
        hearings = request.data.get('hearings') or []
        # Replace-all for UYAP-sourced rows; manually-added hearings are left alone.
        case_file.hearings.filter(source='uyap').delete()
        CaseHearing.objects.bulk_create([
            CaseHearing(case_file=case_file, hearing_date=h['hearing_date'], note=h.get('note', ''), source='uyap')
            for h in hearings if h.get('hearing_date')
        ])
        return Response({'synced': len(hearings)}, status=200)


class SyncCaseDocumentsView(APIView):
    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, case_file_id):
        case_file = get_object_or_404(CaseFile, id=case_file_id, owner=request.user)
        documents = request.data.get('documents') or []
        synced = 0
        for doc in documents:
            evrak_id = doc.get('uyap_evrak_id')
            if not evrak_id:
                continue
            CaseDocumentSync.objects.update_or_create(
                case_file=case_file, uyap_evrak_id=evrak_id,
                defaults={'title': doc.get('title', ''), 'full_text': doc.get('full_text', '')},
            )
            synced += 1
        return Response({'synced': synced}, status=200)
