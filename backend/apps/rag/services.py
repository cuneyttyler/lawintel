"""Answer generation for AI Sohbet (product.md §5.1, development-plan-v2.md
Phase 4). The rules this module exists to enforce:

- retrieve before answering, and answer only from what was retrieved;
- give the model the passages that bear on the question, each labelled so
  the answer can point at the exact one;
- check the finished answer's references against those passages and tell
  the user about any that do not hold up (apps.rag.verification);
- say so plainly when nothing was found, when no provider is configured,
  or when the provider failed — never dress any of those up as an answer.

`stream_answer` yields events so the UI can show each step as it happens:

    retrieving*  ->  sources  ->  token*  ->  done
                                          ->  error   (provider failed)
"""

from collections.abc import Iterator
from dataclasses import dataclass

from django.conf import settings
from django.db.models import Max

from apps.documents.models import Document
from apps.jurisdictions.models import Source
from apps.search.retrieval import attach_text, retrieve_with_progress

from . import providers
from .masking import mask_identifiers
from .models import AIProviderConfig
from .passages import select_passages
from .providers import TRUNCATED, ProviderError
from .verification import verify_answer

SYSTEM_PROMPT = """Sen Türkiye hukuku için tasarlanmış bir hukuki araştırma asistanısın.

KURALLAR (kesinlikle uy):
1. Yalnızca son kullanıcı mesajındaki KAYNAKLAR bölümünde verilen metinlere dayanarak cevap ver. Kendi genel bilgine güvenerek hukuki bir iddiada bulunma. Önceki mesajlar yalnızca konuşmanın bağlamını anlaman içindir; onlardaki bilgiler bu mesajın kaynaklarında yoksa dayanak olarak kullanma.
2. Her hukuki iddianın sonuna, dayandığı bölümün etiketini köşeli parantez içinde yaz: [1.2] gibi. Etiketler KAYNAKLAR bölümündeki bölüm etiketleridir. Verilmemiş bir etiket uydurma.
3. Kaynaklarda geçmeyen hiçbir esas/karar numarası, kanun numarası veya madde numarası yazma.
4. Verilen kaynaklar soruyu cevaplamak için yeterli değilse bunu açıkça söyle ve tahmin yürütme. "Bu konuda elimde yeterli kaynak yok" demek, yanlış veya kaynaksız bir cevap vermekten her zaman iyidir.
5. Kaynağın türüne göre konuş: Mevzuat metnine dayanan hükümleri doğrudan aktar. Mahkeme kararlarına dayanan değerlendirmelerde, bunların dizinimizdeki kararlardan örnekler olduğunu, içtihadın tamamını temsil etmeyebileceğini ve dizinin {corpus_date} itibarıyla güncel olduğunu belirt.
6. Bu bir hukuki tavsiye değil, hukuki araştırma aracıdır. Nihai değerlendirme ve sorumluluk kullanıcıya aittir.
7. Biçimlendirmeyi sade tut: kısa paragraflar, gerekiyorsa kısa başlıklar, kalın yazı ve maddeler. Tablo ve bağlantı kullanma.
8. Yanıt modu: {mode_instruction}
"""

MODE_INSTRUCTIONS = {
    'plain': 'Sade, hukuk terminolojisine aşina olmayan bir vatandaşın anlayacağı dilde, kısa ve net cevap ver.',
    'professional': 'Bir hukukçuya yönelik, tam atıflı (esas/karar no, madde no), teknik ve hassas bir dille cevap ver.',
}

REWRITE_PROMPT = (
    'Bir hukuki araştırma konuşmasının son sorusunu, önceki mesajlara bakmadan tek başına anlaşılacak kısa bir '
    'arama sorgusuna çevir. Zamirleri ve "bu", "o karar" gibi göndermeleri açık hallerine dönüştür. Yalnızca '
    'sorguyu yaz; açıklama, tırnak veya başka bir şey ekleme.'
)

NOT_FOUND_TEXT = (
    'Bu soruyu cevaplamak için veritabanımda ve mahkemelerin kendi sitelerinde ilgili bir karar veya mevzuat '
    'bulamadım. Lütfen sorunuzu farklı ifade etmeyi deneyin veya Karar Arama sayfasından arama yapın.'
)
TRUNCATION_NOTE = '\n\n(Yanıt uzunluk sınırına ulaştığı için burada kesildi. Devamı için soruyu daraltabilirsiniz.)'

ERROR_MESSAGES = {
    'auth': 'AI sağlayıcısı API anahtarını kabul etmedi. Yöneticinin Admin Paneli → LLM Ayarları bölümünü kontrol etmesi gerekiyor.',
    'rate_limit': 'AI sağlayıcısının kullanım sınırına ulaşıldı. Lütfen biraz sonra yeniden deneyin.',
    'billing': 'AI sağlayıcısı hesabında abonelik veya ödeme sorunu var. Yöneticinin sağlayıcı hesabını kontrol etmesi gerekiyor.',
    'timeout': 'AI sağlayıcısı zamanında yanıt vermedi. Lütfen yeniden deneyin.',
    'unavailable': 'AI sağlayıcısında geçici bir sorun var. Lütfen biraz sonra yeniden deneyin.',
    'bad_request': 'AI sağlayıcısı isteği reddetti (model adı veya ayarlar hatalı olabilir). Yöneticinin LLM Ayarları bölümünü kontrol etmesi gerekiyor.',
    'unknown': 'Yanıt üretilirken beklenmeyen bir hata oluştu.',
}

# Character budgets for what is sent to the model. A general question gets
# a few passages from each of several documents; a chat pinned to one
# document gets much more of that document.
PASSAGES_PER_DOCUMENT = 3
CHARS_PER_DOCUMENT = 2800
PINNED_DOCUMENT_PASSAGES = 10
PINNED_DOCUMENT_CHARS = 10000
HISTORY_MAX_CHARS = 8000
HISTORY_MAX_MESSAGES = 12


@dataclass
class _MatterSource:
    """Duck-types just enough of Document for the sources block to treat a
    matter's synced UYAP evrak the same as a public Document — one
    retrieval/citation mechanism, not two (product.md §7.3). `private`
    marks text that is the lawyer's own case data: identifiers in it are
    masked before it leaves for the model provider."""

    id: str
    title: str
    full_text: str
    url: str = ''
    court_chamber: str = ''
    esas_no: str = ''
    karar_no: str = ''
    doc_type: str = 'case_document'
    source_name: str = 'UYAP Dosyası'
    private: bool = True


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


_TYPE_LABELS = {'decision': 'Mahkeme kararı', 'legislation': 'Mevzuat', 'case_document': 'Dosya evrakı'}


def build_sources(documents: list, question: str, *, pinned: bool = False) -> tuple[str, list[dict]]:
    """The KAYNAKLAR block sent to the model, and the citation list shown
    to the user. Each source is numbered and each passage within it
    labelled n.m; the same labels are what the answer cites and what
    verification checks. Passage offsets point into the document's
    full_text so the UI can open the document at that place."""
    passages_max = PINNED_DOCUMENT_PASSAGES if pinned else PASSAGES_PER_DOCUMENT
    budget = PINNED_DOCUMENT_CHARS if pinned else CHARS_PER_DOCUMENT

    lines: list[str] = []
    citations: list[dict] = []
    for i, doc in enumerate(documents, start=1):
        ref = ' '.join(filter(None, [
            doc.court_chamber, doc.esas_no and f'E.{doc.esas_no}', doc.karar_no and f'K.{doc.karar_no}',
        ]))
        doc_type = getattr(doc, 'doc_type', '')
        private = getattr(doc, 'private', False)
        chosen = select_passages(doc.full_text or '', question, budget_chars=budget, max_passages=passages_max)

        header = ' — '.join(filter(None, [doc.title, _source_name(doc), _TYPE_LABELS.get(doc_type, ''), ref]))
        lines.append(f'[{i}] {header}')
        passages = []
        for j, passage in enumerate(chosen, start=1):
            label = f'{i}.{j}'
            lines.append(f'[{label}] {mask_identifiers(passage.text) if private else passage.text}')
            # The user sees their own data unmasked; only the provider gets the masked copy.
            passages.append({'label': label, 'start': passage.start, 'end': passage.end, 'text': passage.text})
        lines.append('')
        citations.append({
            'index': i,
            'document_id': str(doc.id),
            'title': doc.title,
            'source': _source_name(doc),
            'doc_type': doc_type,
            'url': doc.url,
            'ref': ref,
            'snippet': (chosen[0].text if chosen else (doc.full_text or ''))[:300],
            'passages': passages,
        })
    return '\n'.join(lines).strip(), citations


def _active_provider() -> tuple[str, str, str] | None:
    """(provider, api_key, model) for whichever AIProviderConfig is active,
    or the ANTHROPIC_API_KEY/ANTHROPIC_MODEL environment variables if no
    config row exists. None if neither is configured."""
    if getattr(settings, 'AI_FAKE_PROVIDER', False):
        return 'fake', '', 'fake'   # browser tests only — see providers._fake_stream_chat
    config = AIProviderConfig.objects.filter(is_active=True).first()
    if config is not None:
        return config.provider, config.get_api_key(), config.model
    if settings.AI_LLM_PROVIDER == 'openrouter' and settings.OPENROUTER_API_KEY:
        return 'openrouter', settings.OPENROUTER_API_KEY, settings.AI_LLM_MODEL or 'openai/gpt-4o-mini'
    if settings.ANTHROPIC_API_KEY:
        return 'anthropic', settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_MODEL
    return None


class NoProviderConfigured(Exception):
    """No AI provider is set up, so nothing can be generated."""


def generate(system: str, user: str) -> tuple[str, str]:
    """One complete, non-streamed generation with the active provider, for
    features that need a piece of text rather than a conversation
    (summaries, document analysis, draft sections). Returns (text, model
    name). Raises NoProviderConfigured or ProviderError."""
    active = _active_provider()
    if active is None:
        raise NoProviderConfigured()
    provider, api_key, model = active
    return providers.complete(provider, api_key, model, system, [{'role': 'user', 'content': user}]), model


def trim_history(history: list[dict] | None) -> list[dict]:
    """The most recent turns that fit the budget, oldest first, starting
    with a user turn (providers reject a conversation that opens with the
    assistant)."""
    kept: list[dict] = []
    used = 0
    for message in reversed((history or [])[-HISTORY_MAX_MESSAGES:]):
        content = (message.get('content') or '').strip()
        if not content or message.get('role') not in ('user', 'assistant'):
            continue
        if used + len(content) > HISTORY_MAX_CHARS:
            break
        kept.append({'role': message['role'], 'content': content})
        used += len(content)
    kept.reverse()
    while kept and kept[0]['role'] != 'user':
        kept.pop(0)
    # Providers also reject two turns in a row from the same side, which a
    # failed earlier answer (question saved, no reply) would produce.
    merged: list[dict] = []
    for message in kept:
        if merged and merged[-1]['role'] == message['role']:
            merged[-1] = message
        else:
            merged.append(message)
    return merged


def standalone_query(question: str, history: list[dict], active) -> str:
    """What to search for. A first question is searched as asked. A
    follow-up ("peki ya kiracı ödemezse?") means nothing on its own, so it
    is rewritten into a self-contained query using the conversation — by
    the model when one is configured, otherwise by prepending the previous
    question, which is crude but keeps the topic words in the search."""
    if not history:
        return question
    previous = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
    fallback = f'{previous} {question}'.strip()
    if active is None:
        return fallback
    provider, api_key, model = active
    transcript = '\n'.join(
        f"{'Kullanıcı' if m['role'] == 'user' else 'Asistan'}: {m['content'][:600]}" for m in history[-6:]
    )
    try:
        rewritten = providers.complete(provider, api_key, model, REWRITE_PROMPT, [
            {'role': 'user', 'content': f'KONUŞMA:\n{transcript}\n\nSON SORU: {question}\n\nARAMA SORGUSU:'},
        ]).strip().strip('"“”\'')
    except Exception:
        return fallback
    # A model that ignored the instruction and wrote a paragraph is no use
    # as a search query.
    return rewritten if 0 < len(rewritten) <= 300 and '\n' not in rewritten else fallback


def corpus_date() -> str:
    """When the case-law index was last brought up to date, for the
    "as of" the model is told to mention."""
    latest = Source.objects.filter(source_type_id='court_decision').aggregate(latest=Max('last_synced_at'))['latest']
    return latest.strftime('%d.%m.%Y') if latest else 'bilinmeyen bir tarih'


def stream_answer(question: str, *, mode: str = 'plain', country: str | None = None,
                  scope_document: Document | None = None, scope_matter=None, scope_upload=None,
                  history: list[dict] | None = None) -> Iterator[dict]:
    """Yields event dicts — see the module docstring for the sequence.

    The final event is either `done` (with full_text, citations, grounded,
    verification and truncated) or `error` (with message, kind, and
    `partial`: whatever text had arrived before the failure, so the caller
    can keep it, marked incomplete, instead of losing it)."""
    history = trim_history(history)
    active = _active_provider()

    if scope_document is not None:
        yield {'type': 'retrieving', 'stage': 'db'}
        documents = [scope_document]
    elif scope_upload is not None:
        # The user's own uploaded file: private, so masked like UYAP text.
        yield {'type': 'retrieving', 'stage': 'db'}
        documents = [_MatterSource(
            id=str(scope_upload.id), title=scope_upload.title, full_text=scope_upload.full_text,
            source_name='Yüklenen belge',
        )] if scope_upload.full_text.strip() else []
    elif scope_matter is not None:
        yield {'type': 'retrieving', 'stage': 'db'}
        documents = _documents_from_matter(scope_matter)
    else:
        search_query = standalone_query(question, history, active)
        documents = []
        for kind, payload in retrieve_with_progress(search_query, country=country, limit=6):
            if kind == 'progress':
                yield {'type': 'retrieving', 'stage': payload}
            else:
                documents = payload

    if not documents:
        yield {'type': 'sources', 'citations': [], 'grounded': False}
        yield {'type': 'token', 'text': NOT_FOUND_TEXT}
        yield {'type': 'done', 'grounded': False, 'full_text': NOT_FOUND_TEXT, 'citations': [],
               'verification': {}, 'truncated': False}
        return

    attach_text([d for d in documents if isinstance(d, Document)])
    pinned = scope_document is not None or scope_upload is not None
    sources_block, citations = build_sources(documents, question, pinned=pinned)

    if active is None:
        text = ('AI asistanı şu anda yapılandırılmamış (yöneticinin Admin Paneli → LLM Ayarları bölümünden bir AI '
                f'sağlayıcı eklemesi gerekiyor). Yine de aşağıdaki {len(documents)} ilgili kaynağı buldum, '
                'inceleyebilirsiniz.')
        yield {'type': 'sources', 'citations': citations, 'grounded': False}
        yield {'type': 'token', 'text': text}
        yield {'type': 'done', 'grounded': False, 'full_text': text, 'citations': citations,
               'verification': {}, 'truncated': False}
        return
    provider, api_key, model = active

    yield {'type': 'sources', 'citations': citations, 'grounded': True}

    system = SYSTEM_PROMPT.format(
        mode_instruction=MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS['plain']), corpus_date=corpus_date(),
    )
    messages = [*history, {'role': 'user', 'content': f'KAYNAKLAR:\n\n{sources_block}\n\nSORU: {question}'}]

    parts: list[str] = []
    truncated = False
    try:
        for chunk in providers.stream_chat(provider, api_key, model, system, messages):
            if chunk is TRUNCATED:
                truncated = True
                continue
            parts.append(chunk)
            yield {'type': 'token', 'text': chunk}
    except ProviderError as exc:
        yield {'type': 'error', 'kind': exc.kind, 'message': ERROR_MESSAGES.get(exc.kind, ERROR_MESSAGES['unknown']),
               'partial': ''.join(parts), 'citations': citations}
        return
    except Exception:
        yield {'type': 'error', 'kind': 'unknown', 'message': ERROR_MESSAGES['unknown'],
               'partial': ''.join(parts), 'citations': citations}
        return

    answer = ''.join(parts)
    verification = verify_answer(answer, citations)
    if truncated:
        yield {'type': 'token', 'text': TRUNCATION_NOTE}
        answer += TRUNCATION_NOTE
    yield {'type': 'done', 'grounded': True, 'full_text': answer, 'citations': citations,
           'verification': verification, 'truncated': truncated}
