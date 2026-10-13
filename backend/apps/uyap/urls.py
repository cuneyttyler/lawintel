from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CaseFileViewSet, SyncCaseDocumentsView, SyncCaseFilesView, SyncCaseHearingsView, UyapBridgeDeviceViewSet

router = DefaultRouter()
router.register('devices', UyapBridgeDeviceViewSet, basename='uyap-device')
router.register('case-files', CaseFileViewSet, basename='uyap-case-file')

urlpatterns = [
    path('sync/case-files/', SyncCaseFilesView.as_view(), name='uyap-sync-case-files'),
    path('sync/case-files/<uuid:case_file_id>/hearings/', SyncCaseHearingsView.as_view(), name='uyap-sync-hearings'),
    path('sync/case-files/<uuid:case_file_id>/documents/', SyncCaseDocumentsView.as_view(), name='uyap-sync-documents'),
    *router.urls,
]
