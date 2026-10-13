from django.contrib import admin

from .models import ChatMessage, ChatSession, CitationReport


class MessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    fields = ['role', 'content', 'created_at']
    readonly_fields = ['created_at']


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'scope_document', 'updated_at']
    inlines = [MessageInline]


@admin.register(CitationReport)
class CitationReportAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'status', 'marker', 'note', 'reporter']
    list_filter = ['status']
    readonly_fields = ['reporter', 'message', 'marker', 'note', 'question', 'answer', 'citations', 'verification', 'created_at']
