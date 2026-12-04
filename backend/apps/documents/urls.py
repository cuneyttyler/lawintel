from django.urls import path

from .views import (
    ChamberListView,
    DocumentDetailView,
    DocumentReferencesView,
    DocumentSearchStreamView,
    DocumentSearchView,
    DocumentSimilarView,
    DocumentSummaryView,
    NormTypeListView,
    SearchHistoryView,
)

urlpatterns = [
    path('', DocumentSearchView.as_view(), name='document-search'),
    path('search-stream/', DocumentSearchStreamView.as_view(), name='document-search-stream'),
    path('search-history/', SearchHistoryView.as_view(), name='document-search-history'),
    path('chambers/', ChamberListView.as_view(), name='document-chambers'),
    path('norm-types/', NormTypeListView.as_view(), name='document-norm-types'),
    path('<uuid:pk>/', DocumentDetailView.as_view(), name='document-detail'),
    path('<uuid:pk>/summary/', DocumentSummaryView.as_view(), name='document-summary'),
    path('<uuid:pk>/similar/', DocumentSimilarView.as_view(), name='document-similar'),
    path('<uuid:pk>/references/', DocumentReferencesView.as_view(), name='document-references'),
]
