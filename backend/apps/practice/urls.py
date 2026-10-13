from django.urls import path
from rest_framework.routers import DefaultRouter

from .documents_views import DraftViewSet, UploadedDocumentViewSet
from .views import (
    CalculatorView,
    DeadlineRuleViewSet,
    DeadlineViewSet,
    FolderViewSet,
    LibraryItemViewSet,
    MatterLinkViewSet,
    MatterViewSet,
    PetitionTemplateViewSet,
)

router = DefaultRouter()
router.register('matters', MatterViewSet, basename='matter')
router.register('matter-links', MatterLinkViewSet, basename='matter-link')
router.register('folders', FolderViewSet, basename='folder')
router.register('library-items', LibraryItemViewSet, basename='library-item')
router.register('deadline-rules', DeadlineRuleViewSet, basename='deadline-rule')
router.register('deadlines', DeadlineViewSet, basename='deadline')
router.register('templates', PetitionTemplateViewSet, basename='petition-template')
router.register('uploads', UploadedDocumentViewSet, basename='upload')
router.register('drafts', DraftViewSet, basename='draft')

urlpatterns = [
    path('calculators/<str:key>/', CalculatorView.as_view(), name='calculator'),
    *router.urls,
]
