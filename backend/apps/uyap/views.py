from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from . import sync
from .authentication import DeviceTokenAuthentication
from .models import CaseFile, UyapBridgeDevice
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
        return CaseFile.objects.filter(owner=self.request.user).prefetch_related(
            'hearings', 'synced_documents', 'events',
        )


class IsPairedDevice(permissions.BasePermission):
    """The request was authenticated by a device token, not merely by some
    logged-in user: these endpoints act on the device as well as the user."""

    def has_permission(self, request, view):
        return isinstance(request.auth, UyapBridgeDevice)


class _SyncView(APIView):
    """Base for the extension's endpoints: device-token authenticated only
    (technical.md §12.3), and every successful call marks the device as
    working. All of them are idempotent — the extension re-pushes whatever
    it currently sees, with no diffing of its own (apps.uyap.sync)."""

    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsPairedDevice]

    def case_file(self, request, case_file_id) -> CaseFile:
        return get_object_or_404(CaseFile, id=case_file_id, owner=request.user)

    def ok(self, request, payload: dict) -> Response:
        sync.record_success(request.auth)
        return Response(payload, status=200)


class SyncCaseFilesView(_SyncView):
    """POST /uyap/sync/case-files/ — the dosya list. A dosya seen for the
    first time also gets a matter."""

    def post(self, request):
        case_files = sync.sync_case_files(request.user, request.data.get('dosyalar') or [])
        return self.ok(request, {
            'synced': len(case_files), 'case_file_ids': [str(c.id) for c in case_files],
            # dosya no -> our id, so the extension can address the per-dosya endpoints
            'case_files': {c.uyap_dosya_no: str(c.id) for c in case_files},
        })


class SyncCasePartiesView(_SyncView):
    def post(self, request, case_file_id):
        count = sync.sync_parties(self.case_file(request, case_file_id), request.data.get('parties') or [])
        return self.ok(request, {'synced': count})


class SyncCaseHearingsView(_SyncView):
    """Hearings, and the task each one gets in Görevler."""

    def post(self, request, case_file_id):
        return self.ok(request, sync.sync_hearings(
            self.case_file(request, case_file_id), request.data.get('hearings') or [],
        ))


class SyncCaseEventsView(_SyncView):
    def post(self, request, case_file_id):
        count = sync.sync_events(self.case_file(request, case_file_id), request.data.get('events') or [])
        return self.ok(request, {'synced': count})


class SyncCaseDocumentsView(_SyncView):
    """Documents: each as plain `full_text`, or as the UDF file itself in
    `udf_base64`. A document seen for the first time raises a notification."""

    def post(self, request, case_file_id):
        return self.ok(request, sync.sync_documents(
            self.case_file(request, case_file_id), request.data.get('documents') or [],
        ))


class SyncStatusView(APIView):
    """POST /uyap/sync/status/ — the extension reports that it could not
    read UYAP. Shown under Ayarlar → UYAP Bağlantısı, and the lawyer is
    notified (at most once a day)."""

    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsPairedDevice]

    def post(self, request):
        error = str(request.data.get('error') or '').strip()
        if not error:
            return Response({'detail': 'error alanı zorunludur.'}, status=400)
        sync.record_error(request.auth, error)
        return Response(status=204)
