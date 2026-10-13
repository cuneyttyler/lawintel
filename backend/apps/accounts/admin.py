from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Notification, Organization, User


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'kind', 'created_at', 'read_at']
    list_filter = ['kind']


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ['name', 'created_at']


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    model = User
    list_display = ['email', 'username', 'tier', 'organization', 'is_staff']
    list_filter = ['tier', 'is_staff', 'is_superuser']
    fieldsets = DjangoUserAdmin.fieldsets + (
        ('Legal app profile', {'fields': ('tier', 'organization', 'default_response_mode')}),
    )
