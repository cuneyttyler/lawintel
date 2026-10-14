"""Search and retrieval (product-v2.md §3, development-plan-v2.md Phase 3).

Local first: every query is answered from our own index by two legs run in
the database and fused —

- a lexical leg over `Document.search_vector` (PostgreSQL full-text search:
  Turkish stemming, plus prefix matching on diacritic-folded text so a
  query typed without Turkish characters or in a different inflection
  still matches);
- a semantic leg over `Document.embedding` (pgvector), which finds
  passages that mean the same thing without sharing the words.

The government sites are searched live only when the local index has
nothing for the query, when an exact esas/karar number lookup misses, or
when the caller asks for it. Whatever a live search finds is stored, so the
same query is local the next time.

Until 2026-10 the live leg ran on every query, because the index was too
thin to trust (product.md §14.5). With a populated corpus that is 6–20
seconds of waiting on four external sites for no benefit.
"""

import concurrent.futures
import itertools
import re
from datetime import date
from functools import reduce
from operator import and_, or_

from django import db as django_db
from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import F, Q, Value
from pgvector.django import CosineDistance

from apps.documents.models import Document
from apps.jurisdictions.models import Source

from .adapters import ADAPTER_REGISTRY, LiveResult
from .models import SearchMiss
from .text import keyword_score, normalize_turkish, query_terms, root_of

# Wall-clock budgets for the live leg: each phase runs all sources
# concurrently and gives up on stragglers, so one slow government site
# degrades the answer instead of stalling it.
_SEARCH_PHASE_BUDGET = 10.0
_FETCH_PHASE_BUDGET = 10.0
_FETCH_BUDGET_COUNT = 6  # total full-text fetches across all sources, not per-source

# How many matching rows are scored for relevance. Scoring has to read
# each row's whole text vector (about 0.1 ms per decision, measured), so a
# very common word ("kira") must not mean scoring a tenth of the corpus:
# the most recent RANK_POOL matches are scored and the rest left out.
RANK_POOL = 1000
# The most results any one query returns, across all pages.
RESULT_WINDOW = 200
VECTOR_CANDIDATES = 100
_RRF_K = 60

# Columns a result list never needs and that are large: the text itself
# (tens of kilobytes per decision), its folded copy, its text vector and
# its embedding. Loading them for 200 results is megabytes per search.
# Whoever needs the text for a handful of documents (a page of snippets,
# chat grounding) loads it for those with `attach_text`.
HEAVY_FIELDS = ('full_text', 'normalized_text', 'search_vector', 'embedding')

_CASE_NUMBER_RE = re.compile(r'\b\d{4}/\d{1,7}\b')


# --- the two local legs ------------------------------------------------------

def _term_query(raw: str, folded: str) -> SearchQuery:
    """One query word: its Turkish stem, or any word starting with the root
    of its folded form. The second half is what lets "guncellenmesi" find
    "güncellenmesi", "kira" find "kiracı", and "sözleşmesi" find
    "sözleşmelerin" (see text.root_of). Two-letter words ("iş") match whole
    words only — as a prefix they would match half the language."""
    lexeme = f"'{root_of(folded)}':*" if len(folded) >= 3 else f"'{folded}'"
    return (
        SearchQuery(raw, config='turkish', search_type='plain')
        | SearchQuery(lexeme, config='simple', search_type='raw')
    )


def build_text_queries(q: str) -> tuple[SearchQuery, SearchQuery] | None:
    """(every term, any term), or None when the query has no usable word."""
    terms = query_terms(q)
    if not terms:
        return None
    parts = [_term_query(raw, folded) for raw, folded in terms]
    return reduce(and_, parts), reduce(or_, parts)


# Counting a term's matches stops here: all that matters is which terms are
# rarer than which, and whether a term matches anything at all.
_FREQUENCY_CAP = 1000


def build_query_tiers(qs, q: str) -> tuple[list[SearchQuery], bool]:
    """The query at decreasing strictness, and whether the strictest tier
    still contains every term the user typed.

    A question typed in full ("kiracı kira bedelini ödemezse kiraya veren
    ne yapabilir") almost never has every word in one document. Falling
    straight back to "any word" would let a document that merely repeats
    "kira" outrank one containing five of the six terms. So:

    - terms that match nothing at all in `qs` are set aside — they cannot
      help choose between documents, and requiring them would empty every
      strict tier;
    - the rest are ordered rarest first, the rarest being the most
      specific to what the user is after;
    - tier 0 requires all of them, and each later tier drops the most
      common remaining one, down to the rarest alone; the last tier is
      "any of them".
    """
    terms = query_terms(q)
    if not terms:
        return [], False
    parts = [_term_query(raw, folded) for raw, folded in terms]
    counted = [
        (qs.filter(search_vector=part).values('id')[:_FREQUENCY_CAP + 1].count(), index, part)
        for index, part in enumerate(parts)
    ]
    present = [part for count, _, part in sorted(counted, key=lambda c: (c[0], c[1])) if count > 0]
    if not present:
        return [], False
    tiers = [reduce(and_, present[:count]) for count in range(len(present), 0, -1)]
    if len(present) > 1:
        tiers.append(reduce(or_, present))
    return tiers, len(present) == len(parts)


def _newest(qs):
    return qs.order_by(F('decision_date').desc(nulls_last=True))


def _match_pool(qs, tiers: list[SearchQuery], size: int) -> dict:
    """Up to `size` matching document ids, each mapped to the strictest
    tier it satisfied (0 = every term). Within a tier the most recent
    documents are taken.

    Each tier is a plain "filter by text query, order by date, limit", so
    the planner can choose: for rare terms, the text index then a small
    sort; for a very common one, a walk down the date index that stops as
    soon as it has enough. Neither reads a text vector it does not need.
    Later tiers run only while the pool is not full."""
    pool: dict = {}
    for tier, query in enumerate(tiers):
        remaining = size - len(pool)
        if remaining <= 0:
            break
        matches = _newest(qs.filter(search_vector=query))
        if pool:
            matches = matches.exclude(id__in=list(pool))
        for doc_id in matches.values_list('id', flat=True)[:remaining]:
            pool[doc_id] = tier
    return pool


def lexical_search(qs, q: str, *, limit: int | None = None) -> tuple[list[Document], bool]:
    """Best full-text matches within `qs`, most relevant first: documents
    satisfying a stricter tier of the query (see build_query_tiers) before
    those satisfying a looser one, and by relevance score within a tier.
    Returns (documents, whether any document contained every term)."""
    tiers, complete = build_query_tiers(qs, q)
    if not tiers:
        return [], False
    limit = limit or RESULT_WINDOW

    pool = _match_pool(qs, tiers, RANK_POOL)
    if not pool:
        return [], False
    scored = list(
        Document.objects.filter(id__in=list(pool))
        .select_related('source', 'source__country').defer(*HEAVY_FIELDS)
        .annotate(rank=SearchRank(F('search_vector'), tiers[-1], cover_density=True, normalization=Value(1)))
    )
    scored.sort(key=lambda d: (-pool[d.id], d.rank, d.decision_date or date.min), reverse=True)
    return scored[:limit], complete and 0 in pool.values()


def attach_text(documents) -> None:
    """Loads `full_text` for these documents in one query. Result lists are
    fetched without it (HEAVY_FIELDS); call this on the few that are about
    to be shown or sent to the model."""
    missing = [d for d in documents if 'full_text' in d.get_deferred_fields()]
    if not missing:
        return
    texts = dict(Document.objects.filter(id__in=[d.id for d in missing]).values_list('id', 'full_text'))
    for doc in missing:
        doc.full_text = texts.get(doc.id, '')


def case_number_matches(qs, q: str) -> list[Document]:
    """Documents whose esas or karar number is written out in the query —
    the "I saw E.2021/7042 cited, take me to it" case, which should come
    first whatever else the query says."""
    numbers = _CASE_NUMBER_RE.findall(q)
    if not numbers:
        return []
    return list(
        qs.filter(Q(esas_no__in=numbers) | Q(karar_no__in=numbers))
        .select_related('source', 'source__country').defer(*HEAVY_FIELDS)[:20]
    )


def semantic_search(qs, q: str, *, limit: int = VECTOR_CANDIDATES) -> list[Document]:
    """Documents near the query by embedding, closest first, each tagged
    with `.distance`. Only those within SEARCH_SEMANTIC_MAX_DISTANCE: every
    query has a hundred nearest neighbours, and letting the unrelated ones
    into the fusion would reward documents for merely existing. Empty when
    embeddings are off or the model is not ready in time — search then
    simply runs on the lexical leg."""
    from . import embeddings

    vector = embeddings.embed_query_within(q, settings.SEARCH_QUERY_EMBED_TIMEOUT)
    if vector is None:
        return []
    nearest = (
        qs.filter(embedding__isnull=False)
        .select_related('source', 'source__country').defer(*HEAVY_FIELDS)
        .annotate(distance=CosineDistance('embedding', vector))
        .order_by('distance')[:limit]
    )
    return [doc for doc in nearest if doc.distance <= settings.SEARCH_SEMANTIC_MAX_DISTANCE]


def fuse(*ranked_lists: list[Document], limit: int) -> list[Document]:
    """Reciprocal rank fusion: a document's score is the sum of 1/(k+rank)
    over the lists it appears in. Needs no score calibration between the
    two legs, which have nothing comparable to calibrate."""
    scores: dict = {}
    by_id: dict = {}
    for ranked in ranked_lists:
        for position, doc in enumerate(ranked):
            scores[doc.id] = scores.get(doc.id, 0.0) + 1.0 / (_RRF_K + position + 1)
            by_id.setdefault(doc.id, doc)
    ordered = sorted(scores, key=scores.get, reverse=True)
    return [by_id[doc_id] for doc_id in ordered[:limit]]


def local_search(qs, q: str, *, limit: int | None = None) -> dict:
    """Both legs over our own index. `found` is what decides whether the
    live sites are consulted: a lexical match, or a semantic match close
    enough to stand on its own. Semantic neighbours alone are not evidence
    that we hold anything relevant — every query has nearest neighbours."""
    limit = limit or RESULT_WINDOW
    exact = case_number_matches(qs, q)
    lexical, has_all_terms = lexical_search(qs, q, limit=limit)
    semantic = semantic_search(qs, q) if (lexical or settings.SEARCH_SEMANTIC_ONLY) else []

    if lexical or exact:
        documents = fuse(exact, lexical, semantic, limit=limit)
        if exact:  # a number written out in the query is not a ranking question
            exact_ids = {d.id for d in exact}
            documents = exact + [d for d in documents if d.id not in exact_ids]
        return {'documents': documents[:limit], 'found': True, 'has_all_terms': has_all_terms or bool(exact),
                'semantic': bool(semantic), 'more_available': len(lexical) >= limit}

    close = [d for d in semantic if d.distance <= settings.SEARCH_SEMANTIC_ONLY_MAX_DISTANCE]
    return {'documents': close[:limit], 'found': bool(close), 'has_all_terms': False,
            'semantic': bool(close), 'more_available': False}


def record_miss(q: str, doc_type: str = '') -> None:
    """Remembers a query our index had nothing for (apps.search.models)."""
    normalized = ' '.join(normalize_turkish(q).split())[:255]
    if not normalized:
        return
    updated = SearchMiss.objects.filter(normalized_query=normalized).update(count=F('count') + 1, query=q[:255])
    if not updated:
        SearchMiss.objects.get_or_create(
            normalized_query=normalized, defaults={'query': q[:255], 'doc_type': doc_type},
        )


def rank_by_keywords(documents, keywords: list[str]) -> list[Document]:
    return sorted(documents, key=lambda d: keyword_score(f'{d.title} {d.full_text}', keywords), reverse=True)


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


# --- the live leg ------------------------------------------------------------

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
        raw = live_result.document or adapter.fetch_document(live_result.external_id, metadata=live_result.metadata)
    except Exception:
        return None
    if raw is None or not raw.full_text.strip():
        return None
    from apps.documents import extraction
    from apps.documents.indexing import index_document

    if extraction.rejection_reason(extraction.clean_text(raw.full_text), raw.doc_type):
        return None

    return index_document(Document(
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
        finality=raw.finality,
        full_text=raw.full_text,
    ), source_facts=raw.extra)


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


# --- pipelines ---------------------------------------------------------------

def search_pipeline(qs, q: str, *, country: str | None = None, sort: str = 'relevance',
                    live: bool = False, lookup_numbers: tuple[str, ...] = (), doc_type: str = ''):
    """The search behind Karar Arama and Mevzuat Arama, as a generator:
    yields ('progress', stage) for each stage that actually runs — 'db',
    then 'live' only if the live sites are consulted — and finally
    ('result', {...}).

    `qs` is the already-filtered base queryset. The live sites are searched
    when the local index has fewer than SEARCH_MIN_LOCAL_RESULTS matches,
    when `live` is set, or when `lookup_numbers` is given (the esas/karar
    number filters, with no query text) and nothing local matched them.

    Result keys: documents (list, or the QuerySet itself when there is no
    query text), fallback (no document contains every term; closest shown),
    live_search (the live sites were consulted), live_added (how many
    documents fetched from them are among the results), semantic (the embedding
    leg contributed), more_available (more matches exist than are returned).
    """
    result = {'documents': qs, 'fallback': False, 'live_search': False, 'live_added': 0, 'semantic': False,
              'more_available': False}

    if not q:
        if lookup_numbers and settings.LIVE_SEARCH_ENABLED and not qs.exists():
            # Following a citation to a decision we do not hold yet: ask
            # the sites for the number itself. Best effort — it relies on
            # their keyword search matching a case number. `qs` is lazy, so
            # the caller evaluating it afterwards sees whatever was stored.
            yield ('progress', 'live')
            result['live_search'] = True
            live_search_and_ingest(' '.join(lookup_numbers), country=country, limit=8)
        yield ('result', result)
        return

    yield ('progress', 'db')
    result.update(_local_results(qs, q, sort))

    local_count = len(result['documents'])
    if local_count == 0:
        record_miss(q, doc_type)

    if settings.LIVE_SEARCH_ENABLED and (live or local_count < settings.SEARCH_MIN_LOCAL_RESULTS):
        yield ('progress', 'live')
        result['live_search'] = True
        fetched = {d.id for d in live_search_and_ingest(q, country=country, limit=8)}
        if fetched:
            # What the sites return is not trusted to be relevant: for a
            # query of several words they answer with loosely related or
            # simply recent decisions. The fetched documents are in our
            # index now, so the same search is run again and they appear
            # only if they match, in the place their relevance gives them.
            known = {d.id for d in result['documents']}
            result.update(_local_results(qs, q, sort))
            result['live_added'] = sum(1 for d in result['documents'] if d.id in fetched and d.id not in known)

    yield ('result', result)


def _local_results(qs, q: str, sort: str) -> dict:
    """The search over our own index: documents and the flags describing
    how they were found."""
    if q.startswith('"') and q.endswith('"') and len(q) > 2:
        # Exact-phrase search — a quoted phrase is a deliberately precise
        # request, so no semantic leg and no "closest match" padding. Still
        # diacritic-folded: a keyboard without Turkish characters shouldn't
        # defeat an otherwise-correct phrase.
        phrase = ' '.join(normalize_turkish(q[1:-1]).split())
        documents = list(
            _newest(qs.filter(search_vector=SearchQuery(phrase, config='simple', search_type='phrase')))
            .select_related('source', 'source__country').defer(*HEAVY_FIELDS)[:RESULT_WINDOW]
        ) if phrase else []
        return {'documents': documents, 'fallback': False, 'semantic': False,
                'more_available': len(documents) >= RESULT_WINDOW}

    if sort == 'newest':
        # Chronological order is the whole request: lexical matches only,
        # all-terms matches if there are any, otherwise any-term matches.
        queries = build_text_queries(q)
        documents, fallback = [], False
        if queries is not None:
            all_terms, any_term = queries
            base = _newest(qs.select_related('source', 'source__country').defer(*HEAVY_FIELDS))
            documents = list(base.filter(search_vector=all_terms)[:RESULT_WINDOW])
            if not documents:
                documents = list(base.filter(search_vector=any_term)[:RESULT_WINDOW])
                fallback = bool(documents)
        exact = case_number_matches(qs, q)
        if exact:
            documents = exact + [d for d in documents if d.id not in {e.id for e in exact}]
        return {'documents': documents, 'fallback': fallback, 'semantic': False,
                'more_available': len(documents) >= RESULT_WINDOW}

    found = local_search(qs, q)
    return {'documents': found['documents'], 'fallback': found['found'] and not found['has_all_terms'],
            'semantic': found['semantic'], 'more_available': found['more_available']}


def retrieve_with_progress(query: str, *, country: str | None = None, limit: int = 8):
    """Grounding retrieval for AI Sohbet: the same local-first rule as
    search, without filters. Yields ('progress', stage) for the stages that
    run, then ('result', documents)."""
    yield ('progress', 'db')
    qs = Document.objects.all()
    if country:
        qs = qs.filter(source__country_id=country)

    documents = dedup_by_content_hash(local_search(qs, query, limit=limit * 3)['documents'])[:limit]
    if not documents:
        record_miss(query)
        if settings.LIVE_SEARCH_ENABLED:
            yield ('progress', 'live')
            # As in search: what the sites send back is used only if it
            # matches the question once it is in our index. An answer built
            # on an unrelated decision is worse than "not found".
            if live_search_and_ingest(query, country=country, limit=8):
                documents = dedup_by_content_hash(local_search(qs, query, limit=limit * 3)['documents'])
    documents = documents[:limit]
    attach_text(documents)
    yield ('result', documents)


def retrieve(query: str, *, country: str | None = None, limit: int = 8) -> list[Document]:
    """Non-streaming wrapper around retrieve_with_progress."""
    documents: list[Document] = []
    for kind, payload in retrieve_with_progress(query, country=country, limit=limit):
        if kind == 'result':
            documents = payload
    return documents
