from rest_framework.routers import DefaultRouter

from .views import CrawlJobViewSet

router = DefaultRouter()
router.register('crawl-jobs', CrawlJobViewSet, basename='crawl-job')

urlpatterns = router.urls
