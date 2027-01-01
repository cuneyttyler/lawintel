from celery import shared_task
from django.conf import settings
from django.db import connection

from apps.documents.models import Document, DocumentChunk

# Any constant works; it only has to be the same in every worker.
_EMBED_LOCK_KEY = 0x4C41575F454D42  # "LAW_EMB"


def _chunk_document(title: str, full_text: str, chunk_size: int = 1200, max_chunks: int = 16) -> list[str]:
    text = (full_text or '').strip()
    if not text:
        return [title.strip()] if title.strip() else []
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n and len(chunks) < max_chunks:
        end = min(start + chunk_size, n)
        if end < n:
            nl = text.rfind('\n', start + chunk_size // 2, end)
            if nl > start:
                end = nl + 1
        piece = text[start:end].strip()
        if piece:
            prefix = f'{title}\n' if start == 0 and title else ''
            chunks.append(f'{prefix}{piece}')
        start = end
    return chunks


@shared_task
def embed_pending_documents(batch_size: int = 16, max_batches: int = 25) -> int:
    """Computes chunked Qwen3-Embedding-0.6B embeddings for documents that do not have
    one yet, oldest first."""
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
            all_texts: list[str] = []
            doc_slices: list[tuple[Document, list[str], int, int]] = []
            for doc in docs:
                chunks = _chunk_document(doc.title, doc.full_text)
                start_idx = len(all_texts)
                all_texts.extend(chunks)
                doc_slices.append((doc, chunks, start_idx, len(all_texts)))

            vectors = embed_passages(all_texts) if all_texts else []
            chunk_objs: list[DocumentChunk] = []
            for doc, chunks, start_idx, end_idx in doc_slices:
                doc_vecs = vectors[start_idx:end_idx]
                if doc_vecs:
                    doc.embedding = doc_vecs[0]
                    for idx, (ctext, vec) in enumerate(zip(chunks, doc_vecs)):
                        chunk_objs.append(DocumentChunk(
                            document=doc,
                            chunk_index=idx,
                            text=ctext,
                            token_count=len(ctext.split()),
                            embedding=vec,
                        ))
            DocumentChunk.objects.filter(document__in=docs).delete()
            if chunk_objs:
                DocumentChunk.objects.bulk_create(chunk_objs)
            Document.objects.bulk_update([d for d in docs if d.embedding is not None], ['embedding'])
            done += len(docs)
        else:
            if Document.objects.filter(embedding__isnull=True).exists():
                embed_pending_documents.apply_async((batch_size, max_batches), countdown=1)
        return done
    finally:
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_unlock(%s)', [_EMBED_LOCK_KEY])
