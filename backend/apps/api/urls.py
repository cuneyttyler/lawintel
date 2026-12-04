from django.urls import include, path

from .views import health, ready

urlpatterns = [
    path('health/', health, name='health'),
    path('health/ready/', ready, name='health-ready'),
    path('auth/', include('apps.accounts.urls')),
    path('notifications/', include('apps.accounts.notification_urls')),
    path('jurisdictions/', include('apps.jurisdictions.urls')),
    path('documents/', include('apps.documents.urls')),
    path('chat/', include('apps.rag.urls')),
    path('uyap/', include('apps.uyap.urls')),
    path('practice/', include('apps.practice.urls')),
    path('ingestion/', include('apps.ingestion.urls')),
    path('directory/', include('apps.directory.urls')),
]
