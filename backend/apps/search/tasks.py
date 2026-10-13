from celery import shared_task
from django.conf import settings
from django.db import connection

from apps.documents.models import Document

# Any constant works; it only has to be the same in every worker.
_EMBED_LOCK_KEY = 0x4C41575F454D42  # "LAW_EMB"


@shared_task
def embed_pending_documents(batch_size: int = 32, max_batches: int = 25) -> int:
    """Computes embeddings for documents that do not have one yet, oldest
    first. Scheduled every couple of minutes; the crawler never embeds
    inline, so this backlog is the only path by which a document becomes
    reachable by semantic search.

    A PostgreSQL advisory lock keeps two runs from embedding the same rows
    when a run takes longer than the schedule interval. Returns the number
    of documents embedded.
    """
    if not settings.EMBEDDINGS_ENABLED:
        return 0

    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(%s)', [_EMBED_LOCK_KEY])
        if not cursor.fetchone()[0]:
            return 0
    try:
        from .embeddings import embed_passages

        done = 0
        for _ in range(max_batches):
            docs = list(
                Document.objects.filter(embedding__isnull=True)
                .order_by('fetched_at').only('id', 'title', 'full_text')[:batch_size]
            )
            if not docs:
                break
            vectors = embed_passages([f'{doc.title} {doc.full_text}'[:2000] for doc in docs])
            for doc, vector in zip(docs, vectors):
                doc.embedding = vector
            Document.objects.bulk_update(docs, ['embedding'])
            done += len(docs)
        else:
            # Used the whole budget and there may be more: carry straight on
            # in a fresh task rather than waiting for the next schedule tick.
            if Document.objects.filter(embedding__isnull=True).exists():
                embed_pending_documents.apply_async((batch_size, max_batches), countdown=1)
        return done
    finally:
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_unlock(%s)', [_EMBED_LOCK_KEY])
