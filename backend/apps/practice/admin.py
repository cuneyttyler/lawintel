from django.contrib import admin

from .models import Deadline, DeadlineRule, FeeCalculation, Folder, LibraryItem, Matter, MatterLink, PetitionTemplate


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
