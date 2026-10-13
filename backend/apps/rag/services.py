"""RAG answer generation (product.md §5.1 — the non-negotiable design principles):
retrieve before answering, never assert an unsourced claim, show the actual
retrieved passages alongside the answer, and say so explicitly when nothing
grounds the question instead of guessing.

Streams as a sequence of events so the frontend can show a retrieval-loading
state before generation starts, then render tokens as they arrive rather than
waiting for the full response (technical.md §7's SSE design, now implemented
rather than deferred).
"""

from collections.abc import Iterator
from dataclasses import dataclass

from django.conf import settings

from apps.documents.models import Document
from apps.search.retrieval import retrieve_with_progress

from . import providers
from .models import AIProviderConfig

SYSTEM_PROMPT = """Sen Türkiye hukuku için tasarlanmış bir hukuki araştırma asistanısın.

KURALLAR (kesinlikle uy):
1. Yalnızca sana aşağıda verilen KAYNAKLAR bölümündeki metinlere dayanarak cevap ver. Kendi genel bilgine güvenerek hukuki bir iddiada bulunma.
2. Her hukuki iddiayı, hangi kaynaktan geldiğini [1], [2] gibi kaynak numaralarıyla işaretleyerek belirt.
3. Verilen kaynaklar soruyu cevaplamak için yeterli değilse, bunu açıkça söyle ve tahmin yürütme. "Bu konuda elimde yeterli kaynak yok" demek, yanlış/kaynaksız bir cevap vermekten her zaman iyidir.
4. Bu bir hukuki tavsiye değil, hukuki araştırma aracıdır. Nihai değerlendirme ve sorumluluk her zaman kullanıcıdaki (avukat/vatandaş) kişiye aittir.
5. Yanıt modu: {mode_instruction}
"""

MODE_INSTRUCTIONS = {
    'plain': 'Sade, hukuk terminolojisine aşina olmayan bir vatandaşın anlayacağı dilde, kısa ve net cevap ver.',
    'professional': 'Bir hukukçuya yönelik, tam atıflı (esas/karar no, madde no), teknik ve hassas bir dille cevap ver.',
}

@dataclass
class _MatterSource:
    """Duck-types just enough of Document for _build_sources_block to treat
    matter-linked content (synced UYAP evrak) the same as a public Document —
    one retrieval/citation mechanism, not two (product.md §7.3)."""

    id: str
    title: str
    full_text: str
    url: str = ''
    court_chamber: str = ''
    esas_no: str = ''
    karar_no: str = ''
    source_name: str = 'UYAP Dosyası'


def _source_name(doc) -> str:
    source = getattr(doc, 'source', None)
    return source.name if source is not None else getattr(doc, 'source_name', '')


def _documents_from_matter(matter) -> list:
    """Matter-scoped chat sources: the matter's synced UYAP evrak plus any
    karar/mevzuat explicitly linked to it (apps.practice.MatterLink)."""

    sources = []
    if matter.case_file is not None:
        for doc_sync in matter.case_file.synced_documents.all():
            if doc_sync.full_text.strip():
                sources.append(_MatterSource(
                    id=str(doc_sync.id), title=doc_sync.title or 'UYAP Evrakı',
                    full_text=doc_sync.full_text, source_name=f'UYAP — {matter.case_file.uyap_dosya_no}',
                ))
    for link in matter.links.select_related('document', 'document__source').all():
        if link.document is not None:
            sources.append(link.document)
    return sources


def _build_sources_block(documents: list) -> tuple[str, list[dict]]:
    lines = []
    citations = []
    for i, doc in enumerate(documents, start=1):
        ref = ' '.join(filter(None, [doc.court_chamber, doc.esas_no and f'E.{doc.esas_no}', doc.karar_no and f'K.{doc.karar_no}']))
        excerpt = (doc.full_text or '')[:1500]
        lines.append(f'[{i}] {doc.title} ({ref})\n{excerpt}')
        citations.append({
            'index': i,
            'document_id': str(doc.id),
            'title': doc.title,
            'source': _source_name(doc),
            'url': doc.url,
            'ref': ref,
            'snippet': excerpt[:300],
        })
    return '\n\n'.join(lines), citations


def _active_provider() -> tuple[str, str, str] | None:
    """(provider, api_key, model) for whichever AIProviderConfig is active
    (admin panel — product.md, direct feedback), or the pre-existing
    ANTHROPIC_API_KEY/ANTHROPIC_MODEL env vars if no config row exists yet —
    preserves current behavior for any deployment that hasn't set up the
    admin panel. Returns None if neither is configured."""
    config = AIProviderConfig.objects.filter(is_active=True).first()
    if config is not None:
        return config.provider, config.get_api_key(), config.model
    if settings.ANTHROPIC_API_KEY:
        return 'anthropic', settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_MODEL
    return None


def stream_answer(question: str, *, mode: str = 'plain', country: str | None = None,
                   scope_document: Document | None = None, scope_matter=None) -> Iterator[dict]:
    """Yields event dicts: {'type': 'retrieving', 'stage': ...}* -> {'type':
    'sources', ...} -> {'type': 'token', 'text': ...}* -> {'type': 'done',
    ...}. Callers (the streaming view) forward each event to the client as
    it's produced and use the 'done' event's full_text/citations to persist
    the message.

    For the general (not matter/document-scoped) case, grounding uses the
    same 3-step pipeline as the search UI (product.md §14, direct feedback:
    "let's make AI Sohbet work in similar fashion") — own-index + live
    government-site keyword search, then an embedding rerank against the
    question — so `stage` distinguishes 'db'/'live'/'rerank' rather than one
    opaque "retrieving" state, letting the UI show real progress instead of
    a fake timer."""

    if scope_document is not None:
        yield {'type': 'retrieving', 'stage': 'db'}
        documents = [scope_document]
    elif scope_matter is not None:
        yield {'type': 'retrieving', 'stage': 'db'}
        documents = _documents_from_matter(scope_matter)
    else:
        documents = []
        for kind, payload in retrieve_with_progress(question, country=country, limit=6):
            if kind == 'progress':
                yield {'type': 'retrieving', 'stage': payload}
            else:
                documents = payload

    if not documents:
        text = ('Bu soruyu cevaplamak için veritabanımda ilgili bir karar veya mevzuat bulamadım. '
                'Lütfen sorunuzu farklı ifade etmeyi deneyin veya Karar Arama sayfasından manuel arama yapın.')
        yield {'type': 'sources', 'citations': [], 'grounded': False}
        yield {'type': 'token', 'text': text}
        yield {'type': 'done', 'grounded': False, 'full_text': text, 'citations': []}
        return

    sources_block, citations = _build_sources_block(documents)

    active = _active_provider()
    if active is None:
        text = ('AI asistanı şu anda yapılandırılmamış (Ayarlar → Admin Paneli\'nden bir AI sağlayıcı '
                f'ekleyin). Yine de aşağıdaki {len(documents)} ilgili kaynağı buldum, inceleyebilirsiniz.')
        yield {'type': 'sources', 'citations': citations, 'grounded': False}
        yield {'type': 'token', 'text': text}
        yield {'type': 'done', 'grounded': False, 'full_text': text, 'citations': citations}
        return
    provider, api_key, model = active

    yield {'type': 'sources', 'citations': citations, 'grounded': True}

    system = SYSTEM_PROMPT.format(mode_instruction=MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS['plain']))
    user_message = f'KAYNAKLAR:\n\n{sources_block}\n\nSORU: {question}'

    full_text_parts: list[str] = []
    try:
        for chunk in providers.stream_chat(provider, api_key, model, system, user_message):
            full_text_parts.append(chunk)
            yield {'type': 'token', 'text': chunk}
    except Exception as exc:
        yield {'type': 'error', 'message': f'Yanıt üretilirken bir hata oluştu: {exc}'}
        return

    full_text = ''.join(full_text_parts)
    yield {'type': 'done', 'grounded': True, 'full_text': full_text, 'citations': citations}
