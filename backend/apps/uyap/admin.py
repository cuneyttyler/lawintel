from django.contrib import admin

from .models import CaseDocumentSync, CaseEvent, CaseFile, CaseHearing, UyapBridgeDevice


@admin.register(UyapBridgeDevice)
class UyapBridgeDeviceAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner', 'created_at', 'last_success_at', 'last_error_at', 'revoked_at']


class HearingInline(admin.TabularInline):
    model = CaseHearing
    extra = 0


class EventInline(admin.TabularInline):
    model = CaseEvent
    extra = 0


class DocumentSyncInline(admin.TabularInline):
    model = CaseDocumentSync
    extra = 0
    fields = ['uyap_evrak_id', 'title', 'fetched_at']
    readonly_fields = ['fetched_at']


@admin.register(CaseFile)
class CaseFileAdmin(admin.ModelAdmin):
    list_display = ['uyap_dosya_no', 'mahkeme', 'owner', 'last_synced_at']
    inlines = [HearingInline, EventInline, DocumentSyncInline]
