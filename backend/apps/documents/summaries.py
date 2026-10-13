"""AI summaries of decisions and legislation (product-v2.md §7.1).

Generated the first time someone asks for one and stored on the document,
so each document costs one model call, ever. A summary is a convenience
for deciding whether to read the document; it is always shown labelled as
machine-written, next to the document itself.
"""

import re

from django.utils import timezone

from apps.rag.services import NoProviderConfigured, generate
from apps.rag.verification import verify_answer

from .models import Document

# A long decision's reasoning is in the middle and its ruling at the end;
# the opening is mostly the parties and the procedural history.
_HEAD_CHARS = 9000
_TAIL_CHARS = 5000

SYSTEM_PROMPT = """Sen Türk hukuk metinlerini özetleyen bir asistansın. Yalnızca sana verilen metne dayan; metinde olmayan hiçbir bilgi, karar numarası, kanun veya madde numarası ekleme.

Cevabını tam olarak şu üç satırla ver, başka hiçbir şey yazma:
ÖZET: Metnin 2-4 cümlelik özeti.
UYUŞMAZLIK: Uyuşmazlığın veya düzenlemenin konusu, tek cümle.
SONUÇ: Kararın sonucu, birkaç kelimeyle (örneğin "Bozma", "Onama", "Davanın reddi", "İhlal"). Metin bir mevzuat ise veya sonuç metinden anlaşılmıyorsa "-" yaz."""

_LINE_RE = re.compile(r'^\s*\**\s*(ÖZET|UYUŞMAZLIK|SONUÇ)\s*\**\s*:\s*\**\s*(.*)$', re.IGNORECASE)


def _excerpt(text: str) -> str:
    if len(text) <= _HEAD_CHARS + _TAIL_CHARS:
        return text
    return f'{text[:_HEAD_CHARS]}\n\n[…metnin orta bölümü çıkarıldı…]\n\n{text[-_TAIL_CHARS:]}'


def parse_summary(reply: str) -> dict:
    """The three labelled lines, tolerant of a model that adds emphasis or
    wraps a line. Missing parts come back empty."""
    parts = {'ÖZET': [], 'UYUŞMAZLIK': [], 'SONUÇ': []}
    current = None
    for line in reply.splitlines():
        match = _LINE_RE.match(line)
        if match:
            current = match.group(1).upper()
            parts[current].append(match.group(2).strip())
        elif current and line.strip():
            parts[current].append(line.strip())
    clean = {key: ' '.join(value).strip().strip('*').strip() for key, value in parts.items()}
    outcome = clean['SONUÇ']
    return {
        'summary': clean['ÖZET'],
        'dispute_subject': clean['UYUŞMAZLIK'][:500],
        'outcome': '' if outcome in ('-', '—', '') else outcome[:300],
    }


def summarize(document: Document) -> Document:
    """Generates and stores the document's summary if it has none. Raises
    NoProviderConfigured or ProviderError if it cannot."""
    if document.summary_generated_at is not None:
        return document
    reply, model = generate(SYSTEM_PROMPT, f'BAŞLIK: {document.title}\n\nMETİN:\n{_excerpt(document.full_text)}')
    parsed = parse_summary(reply)
    if not parsed['summary']:
        # The model ignored the format: keep what it said rather than nothing.
        parsed['summary'] = reply.strip()[:1500]

    # The same check an answer gets: any case, law or article number in the
    # summary has to be in the document it summarises.
    source = [{'index': 1, 'title': document.title, 'ref': f'{document.esas_no} {document.karar_no}',
               'passages': [{'label': '1.1', 'text': document.full_text}]}]
    written = ' '.join([parsed['summary'], parsed['dispute_subject'], parsed['outcome']])
    flags = [issue['text'] for issue in verify_answer(written, source, grounded=False)['issues'] if issue['text']]

    document.summary = parsed['summary']
    document.dispute_subject = parsed['dispute_subject']
    document.outcome = parsed['outcome']
    document.summary_flags = flags
    document.summary_model = model[:100]
    document.summary_generated_at = timezone.now()
    document.save(update_fields=[
        'summary', 'dispute_subject', 'outcome', 'summary_flags', 'summary_model', 'summary_generated_at',
    ])
    return document


__all__ = ['NoProviderConfigured', 'parse_summary', 'summarize']
