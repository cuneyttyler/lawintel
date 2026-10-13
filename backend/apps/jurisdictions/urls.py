from rest_framework.routers import DefaultRouter

from .views import CountryViewSet, SourceViewSet

router = DefaultRouter()
router.register('countries', CountryViewSet, basename='country')
router.register('sources', SourceViewSet, basename='source')

urlpatterns = router.urls
