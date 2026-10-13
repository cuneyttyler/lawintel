from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AIProviderConfigView,
    AIProviderListView,
    AIProviderModelsView,
    ChatAskStreamView,
    ChatSessionViewSet,
    CitationReportView,
)

router = DefaultRouter()
router.register('sessions', ChatSessionViewSet, basename='chat-session')

urlpatterns = [
    path('sessions/<uuid:session_id>/ask_stream/', ChatAskStreamView.as_view(), name='chat-ask-stream'),
    path('messages/<uuid:message_id>/report/', CitationReportView.as_view(), name='chat-message-report'),
    path('admin/ai-config/', AIProviderConfigView.as_view(), name='ai-provider-config'),
    path('admin/ai-config/providers/', AIProviderListView.as_view(), name='ai-provider-list'),
    path('admin/ai-config/models/', AIProviderModelsView.as_view(), name='ai-provider-models'),
    *router.urls,
]
