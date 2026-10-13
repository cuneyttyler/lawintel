from django.contrib import admin
from django.shortcuts import redirect
from django.urls import path

from apps.jurisdictions.models import Source

from .crawler import DEFAULT_SEED_KEYWORDS, start_crawl_job_async
from .models import CrawlJob


@admin.register(CrawlJob)
class CrawlJobAdmin(admin.ModelAdmin):
    """The crawler page (product.md §14.1): the changelist for this model IS
    the admin panel's crawler UI — change_list_template injects a "start a
    new crawl" form above Django's normal list-of-jobs view, so starting and
    monitoring crawls live in one place. Jobs run in a background thread
    (apps.ingestion.crawler); refresh the page to see progress."""

    change_list_template = 'ingestion/crawljob_changelist.html'
    list_display = (
        'source', 'mode', 'status', 'queries_processed', 'documents_created',
        'documents_updated', 'current_status_note', 'started_at', 'finished_at',
    )
    list_filter = ('source', 'status', 'mode')
    ordering = ('-created_at',)
    readonly_fields = [f.name for f in CrawlJob._meta.fields]

    def has_add_permission(self, request):
        return False  # jobs are created via the custom start view below, not the standard add form

    def has_change_permission(self, request, obj=None):
        return False

    def get_urls(self):
        custom = [
            path('start/', self.admin_site.admin_view(self.start_crawl_view), name='ingestion_crawljob_start'),
        ]
        return custom + super().get_urls()

    def start_crawl_view(self, request):
        if request.method == 'POST':
            source = Source.objects.filter(key=request.POST.get('source'), is_active=True).first()
            if source is not None:
                is_aym = source.key == 'tr-aym'
                raw_keywords = request.POST.get('seed_keywords', '').strip()
                keywords = [] if is_aym else [k.strip() for k in raw_keywords.split(',') if k.strip()]
                max_pages = max(1, min(int(request.POST.get('max_pages') or 5), 300))
                page_size = max(1, min(int(request.POST.get('page_size') or 20), 100))
                job = CrawlJob.objects.create(
                    source=source,
                    mode=CrawlJob.Mode.FULL if is_aym else CrawlJob.Mode.SEED_KEYWORDS,
                    seed_keywords=keywords, max_pages=max_pages, page_size=page_size,
                    requested_by=request.user,
                )
                start_crawl_job_async(job.id)
        return redirect('admin:ingestion_crawljob_changelist')

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['crawl_sources'] = Source.objects.filter(is_active=True).order_by('key')
        extra_context['default_seed_keywords'] = ', '.join(DEFAULT_SEED_KEYWORDS)
        return super().changelist_view(request, extra_context=extra_context)
