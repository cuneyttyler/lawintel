"""Hybrid retrieval (technical.md §7): own-index search fused with each
active source's live_search against the real government sites (adapters.py),
deduped, with live-only hits persisted to our Document table on the way
through — so the freshness gap between "live search found it" and "our index
has it" closes itself on the next query for the same thing, per technical.md
§7's self-healing design.
"""

import concurrent.futures
import itertools

from django import db as django_db
from django.conf import settings
from django.db.models import Q

from apps.documents.models import Document
from apps.jurisdictions.models import Source

from .adapters import ADAPTER_REGISTRY, LiveResult
from .text import compute_content_hash, extract_keywords, keyword_score, normalize_turkish

# Wall-clock budgets for the live leg (technical.md §7: "bounded timeout so a
# slow/unavailable government site degrades gracefully — own-index results
# still return — rather than stalling the whole query"). Each phase runs all
# sources concurrently and gives up on stragglers rather than waiting serially
# for 4 external government sites, which measured ~60s sequential.
_SEARCH_PHASE_BUDGET = 10.0
_FETCH_PHASE_BUDGET = 10.0
_FETCH_BUDGET_COUNT = 6  # total full-text fetches across all sources, not per-source


def keyword_filter(qs, keywords: list[str], *, extra_fields: tuple[str, ...] = ()):
    """OR-match: a document qualifies if it contains ANY keyword. Ranking
    (rank_by_keywords) is what actually orders relevance — this just widens
    the candidate set so one missing word doesn't zero out the results.

    `keywords` are assumed already Turkish-diacritic-normalized (extract_keywords
    does this), so the main text match is against `normalized_text`, not the
    raw `title`/`full_text` — a normalized keyword would never match
    diacritic-containing raw text via plain icontains otherwise."""

    q_obj = Q()
    for kw in keywords:
        q_obj |= Q(normalized_text__icontains=kw)
        for field in extra_fields:
            q_obj |= Q(**{f'{field}__icontains': kw})
    return qs.filter(q_obj)


def rank_by_keywords(documents, keywords: list[str]) -> list[Document]:
    return sorted(documents, key=lambda d: keyword_score(f'{d.title} {d.full_text}', keywords), reverse=True)


def deep_search_rerank(query: str, documents: list[Document]) -> list[Document]:
    """Re-ranks an already-gathered (keyword + live-source) candidate set by
    embedding similarity against the *original* query text (not just its
    extracted keywords) — this is what surfaces a passage that means the
    same thing as the query without sharing its exact words, which pure
    keyword matching structurally cannot do. Runs for every real,
    relevance-sorted search (product.md §14 — "keyword search, then filter
    with an embedding search," now the standard pipeline, not an opt-in
    mode) via `DocumentSearchView`.

    This does real model inference per candidate, so it's not cheap —
    acceptable because it's applied after keyword+live retrieval have
    already narrowed the candidate set, not over the whole corpus. Missing
    embeddings are computed here (in an isolated subprocess — see
    embeddings.embed_batch_isolated for why) and cached back onto the row,
    so repeat searches over the same documents get progressively cheaper.
    If embedding fails entirely (the model crashed, timed out, whatever),
    this returns the candidates unranked rather than raising — a failed
    semantic re-rank should degrade to "just show the keyword results," not
    break the request."""
    if not documents:
        return documents
    from .embeddings import cosine_similarity, embed_batch_isolated

    to_embed = [(f'{doc.title} {doc.full_text}'[:2000], 'passage') for doc in documents if doc.embedding is None]
    if to_embed:
        computed = embed_batch_isolated(to_embed)
        if computed is not None:
            it = iter(computed)
            for doc in documents:
                if doc.embedding is None:
                    doc.embedding = next(it)
                    doc.save(update_fields=['embedding'])

    query_result = embed_batch_isolated([(query, 'query')])
    if query_result is None or any(doc.embedding is None for doc in documents):
        return documents  # embedding unavailable — degrade to Precision-stage order, don't fail the request
    query_vec = query_result[0]

    scored = [(cosine_similarity(query_vec, doc.embedding), doc) for doc in documents]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [doc for _, doc in scored]


def dedup_by_content_hash(documents) -> list[Document]:
    """Collapses exact/near-verbatim duplicates (product.md §14.3, lawyer
    feedback #2) to one representative, tagging it with `.duplicate_count`
    (not a DB field — read by DocumentListSerializer) so the UI can show
    "N benzer karar" instead of silently hiding the others. Order-preserving:
    the first occurrence (already the best-ranked one, since this always
    runs after ranking) is kept as the representative."""
    seen: dict[str, Document] = {}
    result: list[Document] = []
    for doc in documents:
        doc.duplicate_count = 1
        h = doc.content_hash
        if not h:
            result.append(doc)
            continue
        rep = seen.get(h)
        if rep is None:
            seen[h] = doc
            result.append(doc)
        else:
            rep.duplicate_count += 1
    return result


def own_index_search(query: str, *, country: str | None = None, limit: int = 8) -> list[Document]:
    keywords = extract_keywords(query)
    if not keywords:
        return []

    qs = Document.objects.select_related('source')
    if country:
        qs = qs.filter(source__country_id=country)

    candidates = list(keyword_filter(qs, keywords))
    return rank_by_keywords(candidates, keywords)[:limit]


def _search_one_source(source_key: str, adapter_cls, query: str, country: str | None, limit: int):
    """Runs in a worker thread — must manage its own DB connection state."""
    django_db.close_old_connections()
    source = Source.objects.filter(key=source_key, is_active=True).select_related('country').first()
    if source is None or (country and source.country_id != country):
        return None
    try:
        adapter = adapter_cls()
        live_results = adapter.live_search(query, {'country': country}, limit=limit)
    except Exception:
        return None
    return source, adapter, live_results


def _ingest_live_result(source: Source, adapter, live_result: LiveResult) -> Document | None:
    django_db.close_old_connections()
    existing = Document.objects.filter(source=source, external_id=live_result.external_id).first()
    if existing is not None:
        return existing

    try:
        raw = adapter.fetch_document(live_result.external_id, metadata=live_result.metadata)
    except Exception:
        return None
    if raw is None or not raw.full_text.strip():
        return None

    return Document.objects.create(
        source=source,
        external_id=live_result.external_id,
        url=raw.url or live_result.url,
        title=raw.title or live_result.title,
        doc_type=raw.doc_type,
        court_chamber=raw.court_chamber,
        decision_date=raw.decision_date,
        esas_no=raw.esas_no,
        karar_no=raw.karar_no,
        norm_type=raw.norm_type,
        full_text=raw.full_text,
        content_hash=compute_content_hash(raw.full_text),
        normalized_text=normalize_turkish(f'{raw.title or live_result.title} {raw.full_text}'),
    )


def live_search_and_ingest(query: str, *, country: str | None = None, limit: int = 5) -> list[Document]:
    """Query every registered adapter's live_search against the real
    government sites concurrently, then fetch full text for a bounded number
    of the best candidates concurrently, ingesting hits into Document as it
    goes. One source being down/slow/blocked doesn't hold up the others or
    the overall response — see the budget constants above."""

    if not settings.LIVE_SEARCH_ENABLED:
        return []

    # Phase 1: search every source in parallel, bounded overall.
    outcomes = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(len(ADAPTER_REGISTRY), 1)) as pool:
        futures = {
            pool.submit(_search_one_source, key, cls, query, country, limit): key
            for key, cls in ADAPTER_REGISTRY.items()
        }
        done, not_done = concurrent.futures.wait(futures, timeout=_SEARCH_PHASE_BUDGET)
        for f in not_done:
            f.cancel()
        for f in done:
            result = f.result()
            if result is not None:
                outcomes.append(result)

    # Interleave round-robin across sources before truncating to the fetch
    # budget — otherwise whichever source happens first in ADAPTER_REGISTRY
    # (or just returns more hits) would crowd out every other source.
    per_source = [
        [(source, adapter, lr) for lr in live_results]
        for source, adapter, live_results in outcomes
    ]
    candidates = []
    for row in itertools.zip_longest(*per_source):
        candidates.extend(item for item in row if item is not None)
    candidates = candidates[:_FETCH_BUDGET_COUNT]
    if not candidates:
        return []

    # Phase 2: fetch full text for the bounded candidate set in parallel.
    documents: list[Document] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(candidates)) as pool:
        futures = [pool.submit(_ingest_live_result, source, adapter, lr) for source, adapter, lr in candidates]
        done, not_done = concurrent.futures.wait(futures, timeout=_FETCH_PHASE_BUDGET)
        for f in not_done:
            f.cancel()
        for f in done:
            doc = f.result()
            if doc is not None:
                documents.append(doc)
    return documents


def retrieve_with_progress(query: str, *, country: str | None = None, limit: int = 8):
    """The same 3-step pipeline as search_pipeline below, simplified for
    RAG grounding (apps.rag.services.stream_answer): no filters, no sort
    toggle — a chat answer always wants the most relevant grounding, so
    embedding rerank always runs when there's a candidate to rank. Yields
    ('progress', stage) for stage in {'db', 'live', 'rerank'}, then finally
    ('result', documents).

    No early exit on own-index hit count (product.md §14, direct feedback:
    "it doesn't even do live search" — applies equally to chat grounding,
    not just the search UI; a handful of own-index matches isn't evidence
    the best grounding is already found while the index is still thin)."""
    yield ('progress', 'db')
    own = own_index_search(query, country=country, limit=limit)
    seen_ids = {d.id for d in own}

    yield ('progress', 'live')
    live = [d for d in live_search_and_ingest(query, country=country, limit=limit) if d.id not in seen_ids]

    merged = own + live
    keywords = extract_keywords(query)
    ranked = merged if not keywords else rank_by_keywords(merged, keywords)
    deduped = dedup_by_content_hash(ranked)

    if deduped:
        yield ('progress', 'rerank')
        deduped = deep_search_rerank(query, deduped)

    yield ('result', deduped[:limit])


def retrieve(query: str, *, country: str | None = None, limit: int = 8) -> list[Document]:
    """Non-streaming wrapper around retrieve_with_progress for callers that
    don't need progress events — just drains the generator and returns the
    final result."""
    documents: list[Document] = []
    for kind, payload in retrieve_with_progress(query, country=country, limit=limit):
        if kind == 'result':
            documents = payload
    return documents


def search_pipeline(qs, q: str, *, country: str | None = None, sort: str = 'relevance', and_threshold: int = 3):
    """The full 3-step search pipeline (product.md §14, direct feedback),
    as a generator so callers can surface real progress instead of a fake
    timer: yields ('progress', stage) for stage in {'db', 'live', 'rerank'}
    as each stage starts, then finally ('result', {'documents', 'fallback',
    'deep_search'}). Shared by DocumentSearchView (drains it, ignoring
    progress) and DocumentSearchStreamView (forwards progress as SSE
    events) — one implementation, so streaming and non-streaming search
    can never silently diverge in behavior.

    `qs` is the already-filtered base queryset (chamber/date/doc_type/etc.
    already applied by the caller) — this only handles the query-matching
    and ranking logic. Step 3 (embedding rerank) is skipped when
    sort='newest' (explicit chronological order) or there's no query."""
    if not q:
        yield ('result', {'documents': qs, 'fallback': False, 'deep_search': False})
        return

    if q.startswith('"') and q.endswith('"') and len(q) > 1:
        # Exact-phrase search — no fallback, a quoted phrase is a
        # deliberately precise request. Still diacritic-folded: a
        # Turkish-keyboard typo shouldn't defeat an otherwise-correct
        # exact phrase.
        yield ('progress', 'db')
        phrase = normalize_turkish(q[1:-1])
        docs = qs.filter(normalized_text__icontains=phrase)
        yield ('result', {'documents': docs, 'fallback': False, 'deep_search': False})
        return

    yield ('progress', 'db')
    and_qs = qs
    for term in q.split():
        and_qs = and_qs.filter(
            Q(normalized_text__icontains=normalize_turkish(term))
            | Q(esas_no__icontains=term) | Q(karar_no__icontains=term)
        )
    and_results = list(and_qs[:and_threshold])
    # `fallback` is UI messaging only ("no exact match, showing closest
    # results") — it no longer gates whether live search runs; live search
    # always runs below regardless (product.md §14, direct feedback: "it
    # doesn't even do live search").
    fallback_used = len(and_results) < and_threshold

    keywords = extract_keywords(q)
    if not keywords:
        docs = and_results if and_results else []
        yield ('result', {'documents': docs, 'fallback': fallback_used, 'deep_search': False})
        return

    candidates = list(keyword_filter(qs, keywords, extra_fields=('esas_no', 'karar_no')))
    seen_ids = {d.id for d in candidates}
    candidates += [d for d in and_results if d.id not in seen_ids]
    seen_ids.update(d.id for d in and_results)

    yield ('progress', 'live')
    live_docs = live_search_and_ingest(q, country=country, limit=8)
    candidates += [d for d in live_docs if d.id not in seen_ids]

    ranked = rank_by_keywords(candidates, keywords)

    deep_search_used = False
    if sort != 'newest':
        yield ('progress', 'rerank')
        ranked = deep_search_rerank(q, ranked)
        deep_search_used = True

    yield ('result', {'documents': ranked, 'fallback': fallback_used, 'deep_search': deep_search_used})
