from rest_framework.routers import DefaultRouter

from django.urls import path

from .views import CoverageView, CrawlJobViewSet

router = DefaultRouter()
router.register('crawl-jobs', CrawlJobViewSet, basename='crawl-job')

urlpatterns = [
    path('coverage/', CoverageView.as_view(), name='ingestion-coverage'),
    *router.urls,
]
