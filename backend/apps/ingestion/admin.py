from django.contrib import admin
from django.shortcuts import redirect
from django.urls import path

from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY

from . import crawler
from .crawler import DEFAULT_SEED_KEYWORDS
from .models import CrawlJob


@admin.register(CrawlJob)
class CrawlJobAdmin(admin.ModelAdmin):
    """The crawler page (product.md §14.1): the changelist for this model IS
    the admin panel's crawler UI — change_list_template injects a "start a
    new crawl" form above Django's normal list-of-jobs view, so starting and
    monitoring crawls live in one place. Jobs run on the Celery worker
    (apps.ingestion.tasks); refresh the page to see progress. Date-range
    crawls, pause, resume and cancel are in the app's own admin panel."""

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
            adapter_cls = ADAPTER_REGISTRY.get(source.key) if source is not None else None
            if adapter_cls is not None and not crawler.has_active_job(source, CrawlJob.Kind.BACKFILL):
                mode = crawler.default_mode_for(adapter_cls)
                raw_keywords = request.POST.get('seed_keywords', '').strip()
                keywords = [k.strip() for k in raw_keywords.split(',') if k.strip()]
                max_pages = max(1, min(int(request.POST.get('max_pages') or 5), 300))
                page_size = max(1, min(int(request.POST.get('page_size') or 20), 100))
                norm_type_codes = request.POST.getlist('norm_type_codes')
                job = CrawlJob.objects.create(
                    source=source, mode=mode,
                    seed_keywords=keywords if mode == CrawlJob.Mode.SEED_KEYWORDS else [],
                    max_pages=max_pages, page_size=page_size,
                    norm_type_codes=norm_type_codes, requested_by=request.user,
                )
                crawler.start_job(job)
        return redirect('admin:ingestion_crawljob_changelist')

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['crawl_sources'] = Source.objects.filter(is_active=True).order_by('key')
        extra_context['default_seed_keywords'] = ', '.join(DEFAULT_SEED_KEYWORDS)
        norm_choices = []
        for source in extra_context['crawl_sources']:
            adapter_cls = ADAPTER_REGISTRY.get(source.key)
            if adapter_cls and getattr(adapter_cls, 'NORM_TYPE_CODES', None):
                labels = {
                    '1': 'Kanunlar', '2': 'Tüzükler', '3': 'Yönetmelik', '4': 'KHK',
                    '5': 'Mülga Kanun', '7': 'Kurum ve Kuruluş Yönetmelikleri',
                    '8': 'Üniversite Yönetmelikleri', '9': 'Tebliğler', '10': 'Yönetmelik',
                    '19': 'Cumhurbaşkanı Kararnameleri', '20': 'Cumhurbaşkanı Kararları',
                    '21': 'Cumhurbaşkanlığı Yönetmelikleri', '22': 'Genelgeler',
                }
                for code in adapter_cls.NORM_TYPE_CODES:
                    norm_choices.append((str(code), labels.get(str(code), f'Tür {code}')))
        extra_context['norm_type_choices'] = norm_choices
        return super().changelist_view(request, extra_context=extra_context)
