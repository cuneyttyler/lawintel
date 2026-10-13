from django.contrib import admin
from django.urls import include, path

# Default is unbranded "Django administration" — this is the actual admin
# panel staff use daily (crawler, users, matters, etc.), worth naming.
admin.site.site_header = 'Hukuk Asistanı Yönetim Paneli'
admin.site.site_title = 'Hukuk Asistanı Admin'
admin.site.index_title = 'Genel Bakış'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('apps.api.urls')),
]
