"""Bulk-crawl orchestration (product.md §14.1). Loops seed keywords, calls
each adapter's bulk_crawl (apps/search/adapters.py) per keyword, and persists
every hit through the same Document table on-demand live search already
writes to — this is a bulk producer for that existing consumer, not a
parallel data path.
"""

import threading
import traceback

from django import db as django_db
from django.utils import timezone

from apps.documents.models import Document
from apps.jurisdictions.models import Source
from apps.search.adapters import ADAPTER_REGISTRY, RawDocument
from apps.search.embeddings import embed_batch_isolated
from apps.search.text import compute_content_hash, normalize_turkish

from .models import CrawlJob

# A broad-coverage default so the crawler is usable without curating a seed
# list first (product.md §14.1) — common Turkish legal topics spanning civil,
# labor, criminal, administrative and tax matters, chosen for breadth of
# recall rather than any single practice area.
DEFAULT_SEED_KEYWORDS = [
    'tazminat', 'boşanma', 'nafaka', 'velayet', 'kira sözleşmesi', 'kira bedeli tespiti',
    'iş sözleşmesi feshi', 'kıdem tazminatı', 'ihbar tazminatı', 'miras', 'tapu iptali tescil',
    'icra takibi', 'itirazın iptali', 'vergi cezası', 'idari işlemin iptali', 'ceza',
    'hükmün açıklanmasının geri bırakılması', 'trafik kazası', 'manevi tazminat', 'haksız fiil',
    'sözleşmenin feshi', 'alacak davası', 'işe iade', 'ecrimisil', 'kamulaştırma',
]

_AYM_KEY = 'tr-aym'


def _persist(source: Source, raw: RawDocument) -> tuple[Document, bool]:
    """Returns (document, created). Mirrors apps.search.retrieval's own
    ingest-on-hit logic, kept separate because that one runs inline in an
    HTTP request path and this one runs in a long-lived background crawl."""
    existing = Document.objects.filter(source=source, external_id=raw.external_id).first()
    if existing is not None:
        existing.full_text = raw.full_text or existing.full_text
        existing.title = raw.title or existing.title
        existing.content_hash = compute_content_hash(existing.full_text)
        existing.normalized_text = normalize_turkish(f'{existing.title} {existing.full_text}')
        existing.save(update_fields=['full_text', 'title', 'content_hash', 'normalized_text'])
        return existing, False
    doc = Document.objects.create(
        source=source, external_id=raw.external_id, url=raw.url, title=raw.title,
        doc_type=raw.doc_type, court_chamber=raw.court_chamber, decision_date=raw.decision_date,
        esas_no=raw.esas_no, karar_no=raw.karar_no, norm_type=raw.norm_type, full_text=raw.full_text,
        content_hash=compute_content_hash(raw.full_text),
        normalized_text=normalize_turkish(f'{raw.title} {raw.full_text}'),
    )
    return doc, True


def _embed_if_missing(doc: Document) -> None:
    """Computes and stores the embedding inline during the crawl, instead
    of leaving it lazy for a search's first hit (apps.search.retrieval.
    deep_search_rerank still does that as a fallback for older rows). Only
    safe to do inline because of two earlier fixes: the embedding worker is
    a single persistent process reused across calls (not respawned per
    document — that was the pileup that once hung the server), and it's
    warmed at server startup, so this doesn't pay a cold-load tax per
    document. Failures are skipped, not fatal — a crawl of hundreds of
    documents shouldn't abort because embedding one of them failed."""
    if doc.embedding is not None:
        return
    result = embed_batch_isolated([(f'{doc.title} {doc.full_text}'[:2000], 'passage')])
    if result:
        doc.embedding = result[0]
        doc.save(update_fields=['embedding'])


def run_crawl_job(job_id) -> None:
    """The actual crawl. Blocking — callers that want this non-blocking
    (the admin trigger view) run it via start_crawl_job_async below."""
    django_db.close_old_connections()
    job = CrawlJob.objects.select_related('source').get(id=job_id)
    job.status = CrawlJob.Status.RUNNING
    job.started_at = timezone.now()
    job.save(update_fields=['status', 'started_at'])

    adapter_cls = ADAPTER_REGISTRY.get(job.source.key)
    if adapter_cls is None:
        job.status = CrawlJob.Status.ERROR
        job.error_log = f'No adapter registered for source {job.source.key}'
        job.finished_at = timezone.now()
        job.save(update_fields=['status', 'error_log', 'finished_at'])
        return

    adapter = adapter_cls()
    is_aym = job.source.key == _AYM_KEY
    keywords: list[str | None]
    if is_aym:
        keywords = [None]
    else:
        keywords = job.seed_keywords or list(DEFAULT_SEED_KEYWORDS)

    try:
        for kw in keywords:
            job.current_status_note = f'Taranıyor: {kw or "(tam arşiv)"}'
            job.save(update_fields=['current_status_note'])
            for raw in adapter.bulk_crawl(kw, max_pages=job.max_pages, page_size=job.page_size):
                django_db.close_old_connections()
                doc, created = _persist(job.source, raw)
                _embed_if_missing(doc)
                if created:
                    job.documents_created += 1
                else:
                    job.documents_updated += 1
                if (job.documents_created + job.documents_updated) % 5 == 0:
                    job.save(update_fields=['documents_created', 'documents_updated'])
            job.queries_processed += 1
            job.save(update_fields=['queries_processed', 'documents_created', 'documents_updated'])
    except Exception:
        job.status = CrawlJob.Status.ERROR
        job.error_log = traceback.format_exc()
    else:
        job.status = CrawlJob.Status.DONE
    finally:
        job.finished_at = timezone.now()
        job.current_status_note = ''
        job.save()


def start_crawl_job_async(job_id) -> None:
    threading.Thread(target=run_crawl_job, args=(job_id,), daemon=True).start()
