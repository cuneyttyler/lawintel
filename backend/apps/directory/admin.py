from django.contrib import admin

from .models import LawOffice, Lawyer


@admin.register(LawOffice)
class LawOfficeAdmin(admin.ModelAdmin):
    list_display = ('name', 'office_type', 'city', 'district', 'source_type', 'is_verified', 'created_at')
    list_filter = ('office_type', 'source_type', 'is_verified', 'city')
    search_fields = ('name', 'city', 'district', 'email', 'phone')
    ordering = ['city', 'name']
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Lawyer)
class LawyerAdmin(admin.ModelAdmin):
    list_display = ('name', 'office', 'city', 'district', 'source_type', 'is_verified', 'created_at')
    list_filter = ('source_type', 'is_verified', 'city', 'office')
    search_fields = ('name', 'city', 'district', 'email', 'phone', 'bar_number')
    ordering = ['city', 'name']
    readonly_fields = ('created_at', 'updated_at')
    autocomplete_fields = ('office',)
