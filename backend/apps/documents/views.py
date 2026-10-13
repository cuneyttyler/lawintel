import json
from datetime import date

from django.db.models import QuerySet
from django.http import StreamingHttpResponse
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.search.retrieval import dedup_by_content_hash, search_pipeline

from .models import Document
from .serializers import DocumentDetailSerializer, DocumentListSerializer

AND_SUFFICIENT_THRESHOLD = 3


def _sort_newest(items):
    """`sort=newest` (product.md §14.3, lawyer feedback #1 — "en yeni" vs
    "en alakalı"). Works on both a QuerySet (the precise AND/phrase/exact
    paths) and a plain list (the ranked fallback path)."""
    if isinstance(items, QuerySet):
        return items.order_by('-decision_date', '-fetched_at')
    return sorted(items, key=lambda d: (d.decision_date or date.min, d.fetched_at), reverse=True)


def _sse(event: dict) -> bytes:
    return f'data: {json.dumps(event, ensure_ascii=False)}\n\n'.encode('utf-8')


def _apply_filters(params):
    """Shared by DocumentSearchView and DocumentSearchStreamView so the two
    can never silently filter differently — only the presentation
    (paginated JSON vs SSE progress + results) differs between them."""
    qs = Document.objects.select_related('source', 'source__country')

    country = params.get('country')
    if country:
        qs = qs.filter(source__country_id=country)

    source_key = params.get('source')
    if source_key:
        qs = qs.filter(source__key=source_key)

    doc_type = params.get('doc_type')
    if doc_type:
        qs = qs.filter(doc_type=doc_type)

    chamber = params.get('chamber')
    if chamber:
        qs = qs.filter(court_chamber__icontains=chamber)

    norm_type = params.get('norm_type')
    if norm_type:
        qs = qs.filter(norm_type=norm_type)

    date_from = params.get('date_from')
    if date_from:
        qs = qs.filter(decision_date__gte=date_from)

    date_to = params.get('date_to')
    if date_to:
        qs = qs.filter(decision_date__lte=date_to)

    # Exact esas/karar no lookup — precise, not part of the ranked-search
    # pipeline. Either can be given alone.
    esas_no = params.get('esas_no', '').strip()
    karar_no = params.get('karar_no', '').strip()
    if esas_no:
        qs = qs.filter(esas_no__iexact=esas_no)
    if karar_no:
        qs = qs.filter(karar_no__iexact=karar_no)

    return qs, country


class DocumentSearchView(generics.ListAPIView):
    """Unified karar + mevzuat search (product.md §6).

    Query matching: try AND-across-terms first (precise). If that yields
    nothing — e.g. one word in a natural phrase doesn't literally appear
    anywhere, like "güncellenmesi" in a corpus that only discusses "kira
    sözleşmesi" — fall back to (a) OR-across-terms ranked by keyword overlap
    over our own index, PLUS (b) a live query against the real Yargıtay/
    Danıştay/mevzuat.gov.tr/AYM search APIs (apps/search/adapters.py),
    merged and re-ranked together. `fallback: true` is returned so the
    frontend can be honest with the user about which mode produced the
    results — this is also what closes the freshness gap: any live hit gets
    persisted to our own index on the way through (technical.md §7).

    `esas_no`/`karar_no` (exact match, product.md §14.3 feedback #5) are a
    distinct, precise lookup path from `q` — for "I saw a citation to E.2021/
    1234 K.2022/567 in an article, take me straight to it," not a ranked
    search. `sort=newest` (feedback #1) overrides relevance ranking with
    reverse-chronological order. Exact/near-verbatim duplicates are always
    collapsed (feedback #2) via dedup_by_content_hash.

    Standard pipeline for any real query (product.md §14, direct feedback):
    keyword search against our own index AND all live source adapters
    (Yargıtay/Danıştay/AYM/mevzuat.gov.tr) always runs — this used to
    short-circuit once a few exact matches were found in our own index, but
    with that index still far from comprehensive, a handful of local
    matches wasn't evidence the best results were already found. The
    resulting candidates are then reranked by embedding similarity against
    the original query text ("filter the keyword results with an embedding
    search," as specified) — this is what surfaces a semantically-relevant
    passage that shares no exact words with the query, which keyword
    matching structurally cannot. Skipped only when `sort=newest` (explicit
    chronological order beats relevance ranking) or when there's no query
    at all. `deep_search: true` reports whether the embedding rerank
    actually ran, same honesty pattern as the existing `fallback` flag.
    """

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DocumentListSerializer
    fallback_used = False
    deep_search_used = False

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['query'] = self.request.query_params.get('q', '')
        return ctx

    def get_queryset(self):
        params = self.request.query_params
        qs, country = _apply_filters(params)
        sort = params.get('sort', 'relevance')
        q = params.get('q', '').strip()

        result = {'documents': qs, 'fallback': False, 'deep_search': False}
        for kind, payload in search_pipeline(qs, q, country=country, sort=sort, and_threshold=AND_SUFFICIENT_THRESHOLD):
            if kind == 'result':
                result = payload
        documents = result['documents']
        self.fallback_used = result['fallback']
        self.deep_search_used = result['deep_search']

        if sort == 'newest':
            documents = _sort_newest(documents)
        if isinstance(documents, QuerySet):
            # Bounded before materializing — dedup needs a real list to
            # compare content_hash across, but pulling an unbounded table
            # into memory on every broad/unfiltered browse isn't reasonable
            # as the crawler (§14.1) grows the index well past dev-scale.
            documents = list(documents[:500])
        return dedup_by_content_hash(documents)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data['fallback'] = self.fallback_used
        response.data['deep_search'] = self.deep_search_used
        return response


class DocumentSearchStreamView(APIView):
    """SSE variant of DocumentSearchView (product.md §14 — a progress box
    showing the real 3-step pipeline, not a fake timer): progress(db) ->
    progress(live) -> progress(rerank) -> results. Same filters, same
    search_pipeline, same ranking as the plain endpoint (_apply_filters is
    shared) — this exists purely to surface real backend progress to the
    UI as it happens, not a different search.

    Trade-off: results are capped at PAGE_SIZE (20) with no `next` page —
    streaming + DRF pagination don't compose cleanly, and a search result
    set beyond the first page is rarely what a lawyer actually needs paged
    through. The plain DocumentSearchView above still exists, unaffected,
    for any consumer that does need real pagination."""

    permission_classes = [permissions.IsAuthenticated]
    RESULT_LIMIT = 20

    def get(self, request):
        params = request.query_params
        qs, country = _apply_filters(params)
        sort = params.get('sort', 'relevance')
        q = params.get('q', '').strip()

        def event_stream():
            result = {'documents': qs, 'fallback': False, 'deep_search': False}
            for kind, payload in search_pipeline(qs, q, country=country, sort=sort, and_threshold=AND_SUFFICIENT_THRESHOLD):
                if kind == 'progress':
                    yield _sse({'type': 'progress', 'stage': payload})
                else:
                    result = payload

            documents = result['documents']
            if sort == 'newest':
                documents = _sort_newest(documents)
            if isinstance(documents, QuerySet):
                documents = list(documents[:500])
            documents = dedup_by_content_hash(documents)

            serializer = DocumentListSerializer(documents[:self.RESULT_LIMIT], many=True, context={'query': q})
            yield _sse({
                'type': 'results',
                'results': serializer.data,
                'count': len(documents),
                'fallback': result['fallback'],
                'deep_search': result['deep_search'],
            })

        response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response


class DocumentDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DocumentDetailSerializer
    queryset = Document.objects.select_related('source').prefetch_related('articles', 'citations_out')


class ChamberListView(APIView):
    """Real daire/chamber names, derived from what's actually been ingested
    — not a hand-maintained static list (product.md §14.3 feedback #3–4).
    A hardcoded list risks being wrong or stale in a way that actively
    misleads a lawyer filtering by daire; deriving it from real government
    data as it's crawled (apps/ingestion) is self-correcting and needs no
    judicial-structure knowledge baked into the app. Empty/thin until the
    crawler has run for a given source."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = Document.objects.exclude(court_chamber='').values_list('court_chamber', flat=True)
        source_key = request.query_params.get('source')
        if source_key:
            qs = qs.filter(source__key=source_key)
        chambers = sorted(set(qs))
        return Response({'chambers': chambers})


class NormTypeListView(APIView):
    """Real mevzuat norm-hierarchy labels present in the index (product.md
    §14.4) — sourced verbatim from mevzuat.gov.tr's own `mevzuatTurEnumString`
    field, same self-updating rationale as ChamberListView above."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        norm_types = sorted(set(
            Document.objects.filter(doc_type='legislation').exclude(norm_type='').values_list('norm_type', flat=True)
        ))
        return Response({'norm_types': norm_types})
