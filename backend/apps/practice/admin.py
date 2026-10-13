from django.contrib import admin

from .models import Draft, UploadedDocument, Deadline, DeadlineRule, FeeCalculation, Folder, LibraryItem, Matter, MatterLink, PetitionTemplate


@admin.register(Matter)
class MatterAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'stage', 'case_file', 'updated_at']
    list_filter = ['stage']


@admin.register(MatterLink)
class MatterLinkAdmin(admin.ModelAdmin):
    list_display = ['matter', 'document', 'chat_session']


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner', 'parent', 'shared_with_org']


@admin.register(LibraryItem)
class LibraryItemAdmin(admin.ModelAdmin):
    list_display = ['document', 'owner', 'folder', 'created_at']


@admin.register(DeadlineRule)
class DeadlineRuleAdmin(admin.ModelAdmin):
    list_display = ['key', 'name', 'base_event', 'offset_days']


@admin.register(Deadline)
class DeadlineAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'matter', 'due_date', 'source', 'status']
    list_filter = ['source', 'status']


@admin.register(PetitionTemplate)
class PetitionTemplateAdmin(admin.ModelAdmin):
    list_display = ['key', 'title', 'category']


@admin.register(FeeCalculation)
class FeeCalculationAdmin(admin.ModelAdmin):
    list_display = ['calculator_key', 'owner', 'created_at']


@admin.register(UploadedDocument)
class UploadedDocumentAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'text_status', 'size', 'created_at']
    list_filter = ['text_status']
    # Staff see that a document exists, not what it says: this is a
    # lawyer's client material.
    exclude = ['full_text', 'summary', 'chronology', 'embedding', 'file']
    readonly_fields = ['title', 'owner', 'matter', 'original_name', 'size', 'text_status', 'analyzed_at']


@admin.register(Draft)
class DraftAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'matter', 'updated_at']
    exclude = ['body', 'values']
    readonly_fields = ['title', 'owner', 'matter', 'template']
