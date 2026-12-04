from django.urls import path

from . import views

urlpatterns = [
    path('law-offices/search/', views.law_office_search, name='directory-law-office-search'),
    path('lawyers/search/', views.lawyer_search, name='directory-lawyer-search'),
]
