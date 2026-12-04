import re

from django.conf import settings
from django.core.cache import cache
from django.db.models import QuerySet
from django.http import Http404
from django.shortcuts import get_object_or_404
from pgvector.django import CosineDistance
from apps.accounts import plans
from apps.api.sse import sse_response
from apps.api.throttling import ScopedThrottle
from apps.rag.providers import ProviderError
from apps.rag.services import ERROR_MESSAGES
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.search.retrieval import HEAVY_FIELDS, attach_text, dedup_by_content_hash, search_pipeline

from .models import CitationLink, Document, SearchHistory
from .serializers import DocumentDetailSerializer, DocumentListSerializer
from .summaries import NoProviderConfigured, summarize

PAGE_SIZE = 20
# With no query text there is nothing to rank, only filters to apply; this
# many of the newest matching documents can be paged through.
BROWSE_WINDOW = 500
# The filter dropdowns' option lists change only when a crawl adds a new
# chamber or legislation type; a scan of the corpus per page load is waste.
_OPTION_LIST_TTL = 600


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


def _flag(params, name: str) -> bool:
    return params.get(name, '').strip().lower() in ('1', 'true', 'yes', 'on')


def run_search(params):
    """The one search both endpoints run (product-v2.md §3). A generator:
    ('progress', stage) for each stage that actually happens, then
    ('result', {...}) with the final, de-duplicated document list and the
    flags that tell the UI what kind of answer it is.

    Local first. The live government sites are consulted only when the
    local index has nothing, when the request says `live=true`, or when an
    esas/karar number lookup finds nothing locally — see
    apps.search.retrieval.search_pipeline.
    """
    qs, country = _apply_filters(params)
    q = params.get('q', '').strip()
    lookup_numbers = tuple(n for n in (params.get('esas_no', '').strip(), params.get('karar_no', '').strip()) if n)

    result = None
    for kind, payload in search_pipeline(
        qs, q, country=country, sort=params.get('sort', 'relevance'), live=_flag(params, 'live'),
        lookup_numbers=lookup_numbers, doc_type=params.get('doc_type', ''),
    ):
        if kind == 'progress':
            yield ('progress', payload)
        else:
            result = payload

    documents = result['documents']
    if isinstance(documents, QuerySet):
        # No query text: the filtered listing, newest first (the model's
        # default ordering). Bounded before materializing — duplicate
        # collapsing needs a real list.
        documents = list(documents.defer(*HEAVY_FIELDS)[:BROWSE_WINDOW])
        result['more_available'] = len(documents) >= BROWSE_WINDOW
    result['documents'] = dedup_by_content_hash(documents)
    yield ('result', result)


def _flags(result: dict) -> dict:
    return {key: result[key] for key in ('fallback', 'live_search', 'live_added', 'semantic', 'more_available')}


def _record_search_history(request, params, result_count: int) -> None:
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return
    q = (params.get('q') or '').strip()
    if not q:
        return
    kind = (
        SearchHistory.Kind.MEVZUAT
        if params.get('doc_type') == 'legislation'
        else SearchHistory.Kind.KARAR
    )
    filters = {
        k: params.get(k)
        for k in ('source', 'court_chamber', 'norm_type', 'esas_no', 'karar_no', 'sort')
        if params.get(k)
    }
    SearchHistory.objects.create(
        user=request.user,
        kind=kind,
        query=q[:500],
        filters=filters,
        result_count=max(0, int(result_count or 0)),
    )


class DocumentSearchView(generics.ListAPIView):
    """Karar + mevzuat search as ordinary paginated JSON.

    Query matching, in order of precedence:
    - `esas_no` / `karar_no`: exact lookup, a filter rather than a search;
    - `q` in double quotes: that exact phrase;
    - any other `q`: full-text and semantic search fused into one ranking,
      or, with `sort=newest`, full-text matches in date order.

    Flags returned alongside the page:
    - `fallback`: no document contains every search term; the closest
      matches are shown.
    - `live_search`: the government sites were searched for this request.
    - `live_added`: how many documents fetched from them match the query
      and are in the results. What the sites return is not shown unless it
      matches.
    - `semantic`: embedding similarity contributed to the ranking.
    - `more_available`: more documents match than the result window holds.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = 'search'
    serializer_class = DocumentListSerializer
    search_flags: dict = {}

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['query'] = self.request.query_params.get('q', '')
        return ctx

    def get_queryset(self):
        plans.charge_search(self.request, self.request.query_params)
        result = None
        for kind, payload in run_search(self.request.query_params):
            if kind == 'result':
                result = payload
        self.search_flags = _flags(result)
        return result['documents']

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        attach_text(page if page is not None else queryset)  # snippets need the text of this page only
        return page

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data.update(self.search_flags)
        _record_search_history(request, request.query_params, response.data.get('count', 0))
        return response


class DocumentSearchStreamView(APIView):
    """The same search over SSE, so the UI can show that the live sites are
    being consulted while it happens: zero or more `progress` events
    (`stage` is `db`, then `live` only if the live sites are searched),
    then one `results` event carrying a page of results and the flags.

    `page` (1-based) selects the page; `count` is the size of the whole
    result set and `num_pages` how many pages it makes."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = 'search'

    def get(self, request):
        params = request.query_params
        plans.charge_search(request, params)
        try:
            page = max(1, int(params.get('page', '1')))
        except ValueError:
            page = 1

        def event_stream():
            result = None
            for kind, payload in run_search(params):
                if kind == 'progress':
                    yield {'type': 'progress', 'stage': payload}
                else:
                    result = payload

            documents = result['documents']
            num_pages = max(1, -(-len(documents) // PAGE_SIZE))
            current = min(page, num_pages)
            window = documents[(current - 1) * PAGE_SIZE: current * PAGE_SIZE]
            attach_text(window)
            serializer = DocumentListSerializer(window, many=True, context={'query': params.get('q', '').strip()})
            yield {
                'type': 'results',
                'results': serializer.data,
                'count': len(documents),
                'page': current,
                'page_size': PAGE_SIZE,
                'num_pages': num_pages,
                **_flags(result),
            }

        return sse_response(request, event_stream())


class DocumentDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = DocumentDetailSerializer
    queryset = Document.objects.select_related('source').prefetch_related('articles', 'citations_out')

    def get_object(self):
        from django.core.cache import cache
        from django.http import Http404

        pk = self.kwargs['pk']
        obj = self.get_queryset().filter(pk=pk).first()
        if obj is not None:
            return obj
        cached = cache.get(f'live_doc:{pk}')
        if cached is None:
            raise Http404
        return cached


def _split_reference_chunks(text: str, chunk_size: int = 4500, max_chunks: int = 12) -> list[str]:
    text = text.strip()
    if not text:
        return []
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
            chunks.append(piece)
        start = end
    return chunks


_CASE_NO_RE = re.compile(r'(\d{4})\s*/\s*(\d{1,7})')
_ESAS_IN_TEXT_RE = re.compile(r'(?:E\.?|Esas)\s*(?:No)?\s*[:.]?\s*(\d{4})\s*/\s*(\d{1,7})', re.IGNORECASE)
_KARAR_IN_TEXT_RE = re.compile(r'(?:K\.?|Karar)\s*(?:No)?\s*[:.]?\s*(\d{4})\s*/\s*(\d{1,7})', re.IGNORECASE)
_LAW_NO_RE = re.compile(r'(\d{3,5})\s*say[ıi]l[ıi]')


def _case_no(value: str, fallback_re=None, text: str = '') -> str:
    """'2019 / 123' -> '2019/123', from the structured field or else the reference text."""
    m = _CASE_NO_RE.search(value or '')
    if not m and fallback_re is not None:
        m = fallback_re.search(text or '')
    return f'{m.group(1)}/{m.group(2)}' if m else ''


def _find_decision(ref: dict, esas: str, karar: str) -> Document | None:
    """Match a decision by its structured numbers; court narrows ties."""
    if not (esas or karar):
        return None
    qs = Document.objects.filter(doc_type=Document.DocType.DECISION)
    if esas:
        qs = qs.filter(esas_no__iexact=esas)
    if karar:
        qs = qs.filter(karar_no__iexact=karar)
    court = (ref.get('court') or '').strip()
    if court:
        narrowed = qs.filter(court_chamber__icontains=court)
        if narrowed.exists():
            qs = narrowed
    if esas and karar:
        return qs.first()
    # One number alone is only trusted when it identifies a single document
    # (or the court narrowed it to one).
    candidates = list(qs[:2])
    return candidates[0] if len(candidates) == 1 else None


def _find_legislation(ref: dict, law_no: str) -> Document | None:
    if not law_no:
        return None
    return (
        Document.objects.filter(doc_type=Document.DocType.LEGISLATION, title__icontains=law_no).first()
    )


def _persist_document_references(doc: Document, refs: list[dict]) -> list[dict]:
    """Ensure each extracted reference exists as a Document and is linked via CitationLink.

    Matching order: structured fields (esas/karar no + court for decisions,
    law number for legislation), then title, then content hash."""
    from apps.search.text import compute_content_hash

    out = []
    for ref in refs:
        query = (ref.get('query') or ref.get('text') or '').strip()
        if not query:
            continue
        is_law = ref.get('type') == 'legislation'
        doc_type = Document.DocType.LEGISLATION if is_law else Document.DocType.DECISION
        text = str(ref.get('text', ''))
        esas = karar = law_no = ''
        if is_law:
            law_no = (re.sub(r'\D', '', ref.get('law_no') or '') or
                      (_LAW_NO_RE.search(text).group(1) if _LAW_NO_RE.search(text) else ''))
        else:
            esas = _case_no(ref.get('esas_no'), _ESAS_IN_TEXT_RE, text)
            karar = _case_no(ref.get('karar_no'), _KARAR_IN_TEXT_RE, text)

        key = f'{doc_type}:{law_no or ""}{esas}|{karar}' if (law_no or esas or karar) else f'{doc_type}:{query.lower()}'
        chash = compute_content_hash(key)
        target = (
            (_find_legislation(ref, law_no) if is_law else _find_decision(ref, esas, karar))
            or Document.objects.filter(title__iexact=query[:500], doc_type=doc_type).first()
            or Document.objects.filter(content_hash=chash).first()
        )
        if target is None:
            target = Document.objects.create(
                source=doc.source,
                external_id=f'ref:{chash[:40]}',
                title=query[:500],
                doc_type=doc_type,
                court_chamber=(ref.get('court') or '')[:200] if not is_law else '',
                esas_no=esas[:60],
                karar_no=karar[:60],
                content_hash=chash,
            )
        if target.pk != doc.pk:
            CitationLink.objects.get_or_create(
                from_document=doc,
                to_document=target,
                defaults={'citation_text': text[:255]},
            )
        out.append({**ref, 'document_id': str(target.id)})
    return out


class DocumentReferencesView(APIView):
    """Extract clickable legal references (decisions & legislation) from a
    document's text chunk-by-chunk using the active LLM, cached per chunk."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, pk):
        import json
        import re
        from django.core.cache import cache
        from apps.rag import providers
        from apps.rag.services import _active_provider

        try:
            chunk_idx = max(0, int(request.query_params.get('chunk', '0')))
        except ValueError:
            chunk_idx = 0

        doc = Document.objects.filter(pk=pk).first() or cache.get(f'live_doc:{pk}')
        if doc is None:
            return Response({'detail': 'Not found.'}, status=404)

        chunks = _split_reference_chunks(doc.full_text or '')
        total_chunks = len(chunks)
        if not chunks or chunk_idx >= total_chunks:
            return Response({'references': [], 'chunk': chunk_idx, 'total_chunks': total_chunks})

        cache_key = f'doc_refs:{pk}:{chunk_idx}'
        cached_refs = cache.get(cache_key)
        if cached_refs is not None:
            return Response({'references': cached_refs, 'chunk': chunk_idx, 'total_chunks': total_chunks})

        prov = _active_provider()
        if prov is None:
            return Response({'references': [], 'chunk': chunk_idx, 'total_chunks': total_chunks})

        provider_name, api_key, model = prov
        system = (
            'Sen bir Türk hukuk metni analiz asistanısın. Verilen karar metnindeki '
            'tüm kanun/mevzuat atıflarını ve mahkeme/savcılık/daire karar referanslarını '
            'SADECE geçerli bir JSON dizisi olarak döndür. Başka hiçbir açıklama yazma.\n'
            'Format: [{"text": "metinde geçen birebir ifade", "type": "decision" veya "legislation", '
            '"query": "arama için kısa sorgu", "court": "mahkeme/daire adı veya boş", '
            '"esas_no": "2019/123 gibi veya boş", "karar_no": "2020/456 gibi veya boş", '
            '"law_no": "kanun numarası (ör. 6098) veya boş", "article": "madde numarası veya boş"}]\n'
            'Bilinmeyen alanları boş string bırak.\n'
            'En fazla 15 referans döndür.'
        )
        try:
            raw = providers.complete(
                provider_name, api_key, model, system,
                [{'role': 'user', 'content': chunks[chunk_idx]}],
            )
            match = re.search(r'\[.*\]', raw, re.DOTALL)
            refs = json.loads(match.group(0)) if match else []
            if not isinstance(refs, list):
                refs = []
            cleaned = [
                {
                    'text': str(r.get('text', '')).strip(),
                    'type': 'legislation' if r.get('type') == 'legislation' else 'decision',
                    'query': str(r.get('query') or r.get('text') or '').strip(),
                    **{k: str(r.get(k) or '').strip()[:120] for k in ('court', 'esas_no', 'karar_no', 'law_no', 'article')},
                }
                for r in refs
                if isinstance(r, dict) and r.get('text')
            ]
        except Exception:
            cleaned = []

        if cleaned and isinstance(doc, Document):
            cleaned = _persist_document_references(doc, cleaned)

        cache.set(cache_key, cleaned, timeout=1800)
        return Response({'references': cleaned, 'chunk': chunk_idx, 'total_chunks': total_chunks})


def _summary_payload(document) -> dict:
    return {
        'summary': document.summary,
        'dispute_subject': document.dispute_subject,
        'outcome': document.outcome,
        'summary_generated_at': document.summary_generated_at,
        'summary_flags': document.summary_flags,
    }


class DocumentSummaryView(APIView):
    """POST /documents/<id>/summary/ — the document's AI summary, generated
    now if it does not have one yet (one model call per document, ever).
    A paid feature: 402 `subscription_required` for anyone not subscribed,
    signed in or not. Generating one counts against the subscriber's
    allowance; reading one that exists does not. 503 when no AI provider is
    configured or the provider fails.

    A document found by a live search is not stored until someone with a
    subscription asks for its summary; then it is kept, summary included."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = 'ai'

    def post(self, request, pk):
        if not plans.is_subscribed(request.user):
            raise plans.SubscriptionRequired()
        document = Document.objects.filter(pk=pk).first()
        if document is None:
            document = cache.get(f'live_doc:{pk}')
            if document is None:
                raise Http404
            document.save()
        charged = document.summary_generated_at is None
        if charged:
            plans.consume(request.user, plans.AI_DOCUMENT)
        try:
            summarize(document)
        except (NoProviderConfigured, ProviderError) as exc:
            if charged:
                plans.refund(request.user, plans.AI_DOCUMENT)
            if isinstance(exc, NoProviderConfigured):
                return Response({'detail': 'AI asistanı yapılandırılmamış; özet oluşturulamıyor.'}, status=503)
            return Response({'detail': ERROR_MESSAGES.get(exc.kind, ERROR_MESSAGES['unknown'])}, status=503)
        return Response(_summary_payload(document))


class DocumentSimilarView(APIView):
    """GET /documents/<id>/similar/ — documents of the same type whose
    embedding is close to this one's, nearest first. `available` is false
    when this document has no embedding yet."""

    permission_classes = [permissions.AllowAny]
    LIMIT = 8

    def get(self, request, pk):
        document = get_object_or_404(Document.objects.only('id', 'embedding', 'doc_type', 'content_hash'), pk=pk)
        if document.embedding is None:
            return Response({'available': False, 'results': []})
        nearest = (
            Document.objects.filter(embedding__isnull=False, doc_type=document.doc_type)
            .exclude(pk=document.pk).exclude(content_hash=document.content_hash)
            .select_related('source', 'source__country').defer(*HEAVY_FIELDS)
            .annotate(distance=CosineDistance('embedding', document.embedding))
            .order_by('distance')[:self.LIMIT * 3]
        )
        close = [d for d in nearest if d.distance <= settings.SIMILAR_DOCUMENTS_MAX_DISTANCE]
        results = dedup_by_content_hash(close)[:self.LIMIT]
        attach_text(results)
        return Response({'available': True, 'results': DocumentListSerializer(results, many=True).data})


class ChamberListView(APIView):
    """Real daire/chamber names, derived from what's actually been ingested
    — not a hand-maintained static list (product.md §14.3 feedback #3–4).
    A hardcoded list risks being wrong or stale in a way that actively
    misleads a lawyer filtering by daire; deriving it from real government
    data as it's crawled (apps/ingestion) is self-correcting and needs no
    judicial-structure knowledge baked into the app. Empty/thin until the
    crawler has run for a given source."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        source_key = request.query_params.get('source', '')
        cache_key = f'documents:chambers:{source_key}'
        chambers = cache.get(cache_key)
        if chambers is None:
            qs = Document.objects.exclude(court_chamber='')
            if source_key:
                qs = qs.filter(source__key=source_key)
            # DISTINCT in the database: the corpus is far too large to pull
            # every row's chamber into Python to de-duplicate.
            chambers = sorted(qs.order_by().values_list('court_chamber', flat=True).distinct())
            cache.set(cache_key, chambers, _OPTION_LIST_TTL)
        return Response({'chambers': chambers})


class NormTypeListView(APIView):
    """Real mevzuat norm-hierarchy labels present in the index (product.md
    §14.4) — sourced verbatim from mevzuat.gov.tr's own `mevzuatTurEnumString`
    field, same self-updating rationale as ChamberListView above."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        cache_key = 'documents:norm-types'
        norm_types = cache.get(cache_key)
        if norm_types is None:
            norm_types = sorted(
                Document.objects.filter(doc_type='legislation').exclude(norm_type='')
                .order_by().values_list('norm_type', flat=True).distinct()
            )
            cache.set(cache_key, norm_types, _OPTION_LIST_TTL)
        return Response({'norm_types': norm_types})


class SearchHistoryView(APIView):
    """Per-user search history separated into Karar Arama and Mevzuat Arama."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        kind = request.query_params.get('kind', '')
        qs = SearchHistory.objects.filter(user=request.user)
        if kind in (SearchHistory.Kind.KARAR, SearchHistory.Kind.MEVZUAT):
            qs = qs.filter(kind=kind)
        items = [
            {
                'id': str(item.id),
                'kind': item.kind,
                'query': item.query,
                'filters': item.filters,
                'result_count': item.result_count,
                'created_at': item.created_at.isoformat(),
            }
            for item in qs[:100]
        ]
        return Response({'results': items})

    def delete(self, request):
        kind = request.query_params.get('kind', '')
        qs = SearchHistory.objects.filter(user=request.user)
        if kind in (SearchHistory.Kind.KARAR, SearchHistory.Kind.MEVZUAT):
            qs = qs.filter(kind=kind)
        deleted, _ = qs.delete()
        return Response({'deleted': deleted})
