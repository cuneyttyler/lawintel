"""Petition drafting (product.md §8.4): a template filled in from the
matter, precedents suggested from the index, an optional AI-written
section that cites them, and export. Everything produced here is a draft
for the lawyer to review; nothing is filed anywhere.
"""

import io
import re
import zipfile
from xml.sax.saxutils import escape

from apps.documents.models import Document
from apps.rag.services import build_sources, generate
from apps.rag.verification import verify_answer
from apps.search.retrieval import dedup_by_content_hash, local_search

from .models import PetitionTemplate

SECTION_PROMPT = """Sen bir Türk avukatına dilekçe yazımında yardım eden bir asistansın. Sana olayın özeti, talep ve dayanak olabilecek KAYNAKLAR verilecek. Dilekçenin AÇIKLAMALAR bölümünü yaz.

KURALLAR:
1. Yalnızca verilen olay bilgisine ve KAYNAKLAR bölümündeki metinlere dayan. Olay hakkında verilmemiş bir olgu uydurma.
2. Bir karara atıf yaparken mahkemesini ve esas/karar numarasını, kaynak başlığında yazdığı şekliyle aynen kullan. Kaynaklarda olmayan hiçbir karar numarası, kanun numarası veya madde numarası yazma.
3. Kaynaklar talebi desteklemiyorsa bunu uydurma atıflarla kapatma; ilgili paragrafı atıfsız yaz.
4. Numaralı paragraflar halinde, resmi dilekçe üslubuyla yaz. Başlık, hitap, sonuç ve istem bölümlerini yazma; yalnızca açıklamalar.
5. Köşeli parantezli etiketler ([1.1] gibi) kullanma."""


def render_template(template: PetitionTemplate, values: dict) -> str:
    """The template with its {{fields}} filled in. A field with no value
    stays visible as [field_name], so nothing is silently left blank in a
    document that will be signed."""
    body = template.body_template
    for field in template.merge_fields:
        value = str(values.get(field) or '').strip()
        body = body.replace(f'{{{{{field}}}}}', value or f'[{field}]')
    return body


def suggest_precedents(query: str, limit: int = 6) -> list:
    """Court decisions from our own index for a dispute described in words.
    Decisions only: a statute is not a precedent, and the wider retrieval
    used for chat also brings back loosely related legislation. Nothing is
    fetched from the live sites for this."""
    if not query.strip():
        return []
    decisions = Document.objects.filter(doc_type=Document.DocType.DECISION)
    return dedup_by_content_hash(local_search(decisions, query, limit=limit * 3)['documents'])[:limit]


def citation_line(document) -> str:
    """How a decision is cited in a petition, from its own metadata."""
    parts = [document.source.name if document.court_chamber and document.source.name not in document.court_chamber else '',
             document.court_chamber]
    numbers = ', '.join(filter(None, [
        document.esas_no and f'E. {document.esas_no}', document.karar_no and f'K. {document.karar_no}',
    ]))
    date = document.decision_date.strftime('%d.%m.%Y') if document.decision_date else ''
    head = ' '.join(filter(None, parts)) or document.title
    return ', '.join(filter(None, [head, date and f'{date} tarihli', numbers]))


def draft_section(facts: str, request_text: str) -> dict:
    """An AI-written "AÇIKLAMALAR" section grounded in retrieved precedents.
    Returns the text, the sources it was given, and the result of checking
    its references against them — the caller shows all three, and the
    lawyer decides what goes into the draft."""
    documents = suggest_precedents(f'{facts} {request_text}')
    sources_block, citations = build_sources(documents, f'{facts} {request_text}')
    user = (f'OLAY ÖZETİ:\n{facts.strip()}\n\nTALEP:\n{request_text.strip() or "-"}\n\n'
            f'KAYNAKLAR:\n\n{sources_block or "(ilgili kaynak bulunamadı)"}')
    text, _model = generate(SECTION_PROMPT, user)
    # Strip any passage labels the model used despite being told not to:
    # they mean nothing in a petition.
    text = re.sub(r'\s*\[\d{1,2}(?:\.\d{1,2})?\]', '', text).strip()
    verification = verify_answer(text, citations, grounded=False)
    return {
        'text': text,
        'verification': verification,
        'sources': [
            {'document_id': c['document_id'], 'title': c['title'], 'ref': c['ref'], 'source': c['source']}
            for c in citations
        ],
    }


# --- export ------------------------------------------------------------------

def to_docx(title: str, body: str) -> bytes:
    import docx
    from docx.shared import Pt

    document = docx.Document()
    style = document.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)
    document.core_properties.title = title
    for line in body.replace('\r\n', '\n').split('\n'):
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def to_udf(body: str) -> bytes:
    """UYAP's document format: a zip holding content.xml, with the text in
    a CDATA block and one <paragraph> element per line giving its offset
    and length in that text.

    EXPERIMENTAL. Written from descriptions of the format; it has not been
    opened in UYAP Doküman Editörü. Until someone confirms it there, the UI
    labels this export as experimental and Word is the dependable one."""
    text = body.replace('\r\n', '\n')
    paragraphs = []
    offset = 0
    for line in text.split('\n'):
        # Each paragraph covers its line plus the newline that ends it.
        length = len(line) + 1
        paragraphs.append(
            f'<paragraph Alignment="0"><content startOffset="{offset}" length="{length}" /></paragraph>')
        offset += length
    content = text + '\n'
    xml = (
        '<?xml version="1.0" encoding="UTF-8" ?>\n'
        '<template format_id="1.8">\n'
        f'<content><![CDATA[{content.replace("]]>", "]]]]><![CDATA[>")}]]></content>\n'
        '<properties><pageFormat mediaSizeName="1" leftMargin="70.875" rightMargin="70.875" topMargin="70.875" '
        'bottomMargin="70.875" paperOrientation="1" headerFOffset="20.0" footerFOffset="20.0" /></properties>\n'
        f'<elements resolver="hvl-default">\n{chr(10).join(paragraphs)}\n</elements>\n'
        '<styles><style name="default" description="Geçerli" family="Dialog" size="12" bold="false" italic="false" '
        f'foreground="-13421773" FONT_ATTRIBUTE_KEY="{escape("javax.swing.plaf.FontUIResource[family=Dialog,name=Dialog,style=plain,size=12]")}" />'
        '<style name="hvl-default" family="Times New Roman" size="12" description="Gövde" /></styles>\n'
        '</template>\n'
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('content.xml', xml)
    return buffer.getvalue()
