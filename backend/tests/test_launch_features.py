"""Phase 6: summaries, similar decisions, uploads, drafting and export,
deadline reminders."""

import io
import zipfile
from datetime import date, timedelta

import docx
import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.accounts.models import Notification
from apps.documents.summaries import parse_summary
from apps.practice import drafting
from apps.practice.documents_views import key_terms, parse_analysis
from apps.practice.extraction import UnsupportedFile, extract_text
from apps.practice.models import DeadlineReminder, Draft, UploadedDocument
from apps.practice.tasks import send_deadline_reminders
from apps.rag.models import AIProviderConfig
from apps.rag.providers import ProviderError
from apps.rag.services import stream_answer
from apps.uyap.sync import UnreadableDocument, extract_udf_text

from .factories import (
    DeadlineFactory,
    DocumentFactory,
    MatterFactory,
    PetitionTemplateFactory,
    SourceFactory,
    SourceTypeFactory,
)

pytestmark = pytest.mark.django_db

DOCS = '/api/v1/documents/'
UPLOADS = '/api/v1/practice/uploads/'
DRAFTS = '/api/v1/practice/drafts/'


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / 'media'
    return settings.MEDIA_ROOT


@pytest.fixture
def llm(monkeypatch):
    """A configured provider. `llm.reply` is what it answers (or an
    exception to raise); `llm.calls` records the (system, user) it was sent."""
    config = AIProviderConfig(provider='anthropic', model='test-model')
    config.set_api_key('sk-test')
    config.save()

    class Fake:
        reply = ''
        calls: list = []

    def stream_chat(provider, api_key, model, system, messages):
        Fake.calls.append((system, messages[-1]['content']))
        if isinstance(Fake.reply, Exception):
            raise Fake.reply
        yield Fake.reply

    Fake.calls, Fake.reply = [], ''
    monkeypatch.setattr('apps.rag.providers.stream_chat', stream_chat)
    return Fake


def unit(axis: int, lean: float = 0.0) -> list[float]:
    v = [0.0] * 1024
    v[axis] = (1 - lean ** 2) ** 0.5
    v[axis + 1] = lean
    return v


# --- summaries ---------------------------------------------------------------

def test_parse_summary_reads_the_three_labelled_lines():
    parsed = parse_summary(
        'ÖZET: Kiracı kirayı ödememiştir.\nMahkeme tahliyeye karar vermiştir.\n'
        '**UYUŞMAZLIK:** Temerrüt nedeniyle tahliye.\nSONUÇ: Bozma')
    assert parsed == {
        'summary': 'Kiracı kirayı ödememiştir. Mahkeme tahliyeye karar vermiştir.',
        'dispute_subject': 'Temerrüt nedeniyle tahliye.', 'outcome': 'Bozma',
    }
    assert parse_summary('ÖZET: Kanun metni.\nUYUŞMAZLIK: Kira.\nSONUÇ: -')['outcome'] == ''


def test_a_summary_is_generated_once_and_then_served_from_storage(auth_client, llm):
    doc = DocumentFactory(title='Tahliye kararı', full_text='Kiracı temerrüde düşmüş, mahkeme tahliyeye karar vermiştir.')
    llm.reply = 'ÖZET: Kiracı temerrüde düşmüştür.\nUYUŞMAZLIK: Tahliye talebi.\nSONUÇ: Onama'

    first = auth_client.post(f'{DOCS}{doc.id}/summary/')
    second = auth_client.post(f'{DOCS}{doc.id}/summary/')

    assert first.status_code == 200 and second.json() == first.json()
    body = first.json()
    assert (body['summary'], body['dispute_subject'], body['outcome']) == (
        'Kiracı temerrüde düşmüştür.', 'Tahliye talebi.', 'Onama')
    assert body['summary_flags'] == [] and body['summary_generated_at']
    assert len(llm.calls) == 1                       # one model call per document, ever
    assert 'Kiracı temerrüde düşmüş' in llm.calls[0][1]
    detail = auth_client.get(f'{DOCS}{doc.id}/').json()
    assert detail['summary'] == 'Kiracı temerrüde düşmüştür.' and detail['outcome'] == 'Onama'


def test_a_summary_that_mentions_a_number_not_in_the_document_is_flagged(auth_client, llm):
    doc = DocumentFactory(full_text='Karar, 6098 sayılı Kanun madde 315 uyarınca verilmiştir.')
    llm.reply = 'ÖZET: 6098 sayılı Kanun m. 315 ve 2019/4455 sayılı karar uyarınca verilmiştir.\nUYUŞMAZLIK: Kira.\nSONUÇ: Onama'
    assert auth_client.post(f'{DOCS}{doc.id}/summary/').json()['summary_flags'] == ['2019/4455']


def test_a_very_long_document_is_summarised_from_its_opening_and_its_ruling(auth_client, llm):
    doc = DocumentFactory(full_text='BAŞLANGIÇ ' + 'gerekçe ' * 4000 + ' HÜKÜM: bozulmasına karar verildi.')
    llm.reply = 'ÖZET: x\nUYUŞMAZLIK: y\nSONUÇ: Bozma'
    auth_client.post(f'{DOCS}{doc.id}/summary/')
    sent = llm.calls[0][1]
    assert 'BAŞLANGIÇ' in sent and 'HÜKÜM: bozulmasına' in sent and len(sent) < 16000


def test_a_reply_that_ignores_the_format_is_kept_as_the_summary(auth_client, llm):
    doc = DocumentFactory()
    llm.reply = 'Bu karar kira uyuşmazlığına ilişkindir.'
    assert auth_client.post(f'{DOCS}{doc.id}/summary/').json()['summary'] == 'Bu karar kira uyuşmazlığına ilişkindir.'


def test_summary_without_a_provider_or_with_a_failing_one_is_a_503(auth_client, llm):
    doc = DocumentFactory()
    llm.reply = ProviderError('no credit', 'billing')
    response = auth_client.post(f'{DOCS}{doc.id}/summary/')
    assert response.status_code == 503 and 'abonelik' in response.json()['detail']

    AIProviderConfig.objects.all().delete()
    assert auth_client.post(f'{DOCS}{doc.id}/summary/').status_code == 503
    doc.refresh_from_db()
    assert doc.summary_generated_at is None          # nothing half-stored; the next request tries again


def test_summary_endpoint_requires_login_and_a_real_document(api_client, auth_client):
    assert api_client.post(f'{DOCS}{DocumentFactory().id}/summary/').status_code == 401
    assert auth_client.post(f'{DOCS}00000000-0000-0000-0000-000000000000/summary/').status_code == 404


# --- similar decisions -------------------------------------------------------

def test_similar_lists_close_documents_of_the_same_type_nearest_first(auth_client, settings):
    settings.SIMILAR_DOCUMENTS_MAX_DISTANCE = 0.1
    law_source = SourceFactory(key='tr-mevzuat', source_type=SourceTypeFactory(key='legislation'))
    target = DocumentFactory(title='Hedef', embedding=unit(0))
    DocumentFactory(title='En yakın', embedding=unit(0, 0.05))
    DocumentFactory(title='Yakın', embedding=unit(0, 0.3))
    DocumentFactory(title='Uzak', embedding=unit(0, 0.8))              # beyond the cutoff
    DocumentFactory(title='Mevzuat', embedding=unit(0, 0.01), source=law_source, doc_type='legislation')
    DocumentFactory(title='Vektörsüz')
    DocumentFactory(title='Kopya', full_text=target.full_text, embedding=unit(0))   # the same text again

    body = auth_client.get(f'{DOCS}{target.id}/similar/').json()

    assert body['available'] is True
    assert [r['title'] for r in body['results']] == ['En yakın', 'Yakın']


def test_similar_says_when_the_document_has_no_embedding_yet(auth_client):
    body = auth_client.get(f'{DOCS}{DocumentFactory().id}/similar/').json()
    assert body == {'available': False, 'results': []}


# --- text extraction ---------------------------------------------------------

def _pdf(text: str) -> bytes:
    """A one-page PDF with `text` on it, with a valid cross-reference table."""
    stream = f'BT /F1 18 Tf 20 100 Td ({text}) Tj ET'.encode('latin-1')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = io.BytesIO()
    out.write(b'%PDF-1.4\n')
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f'{number} 0 obj\n'.encode() + body + b'\nendobj\n')
    xref = out.tell()
    out.write(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode())
    for offset in offsets:
        out.write(f'{offset:010d} 00000 n \n'.encode())
    out.write(f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return out.getvalue()


def _docx(*paragraphs: str) -> bytes:
    document = docx.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = 'Davacı', 'Ayşe Yılmaz'
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_text_is_extracted_from_each_supported_format():
    assert extract_text('dilekce.pdf', _pdf('Kira sozlesmesi feshi')) == 'Kira sozlesmesi feshi'
    assert extract_text('Dilekçe.DOCX', _docx('Sayın Hâkimliğe,', 'Talebimiz şudur.')) == (
        'Sayın Hâkimliğe,\nTalebimiz şudur.\nDavacı | Ayşe Yılmaz')
    assert extract_text('evrak.udf', drafting.to_udf('UYAP belgesi\nİkinci satır')) == 'UYAP belgesi\nİkinci satır'
    assert extract_text('not.txt', 'Düz metin, Türkçe: ğüşıöç'.encode('utf-8')) == 'Düz metin, Türkçe: ğüşıöç'
    assert extract_text('eski.txt', 'Windows kodlaması: ğüşıöç'.encode('cp1254')) == 'Windows kodlaması: ğüşıöç'


def test_a_pdf_with_no_text_layer_gives_an_empty_string():
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)   # what a scan looks like to a text extractor
    buffer = io.BytesIO()
    writer.write(buffer)
    assert extract_text('tarama.pdf', buffer.getvalue()) == ''


@pytest.mark.parametrize('name,data', [
    ('bozuk.pdf', b'this is not a pdf'), ('bozuk.docx', b'not a zip'), ('bozuk.udf', b'not a zip'),
])
def test_a_corrupt_file_is_reported_as_unreadable(name, data):
    with pytest.raises(UnreadableDocument):
        extract_text(name, data)


@pytest.mark.parametrize('name', ['resim.png', 'tablo.xlsx', 'eski.doc', 'uzantisiz'])
def test_other_formats_are_refused(name):
    with pytest.raises(UnsupportedFile):
        extract_text(name, b'x')


def test_a_zip_bomb_is_refused_before_it_is_expanded():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('content.xml', b'0' * (90 * 1024 * 1024))
    with pytest.raises(UnreadableDocument):
        extract_text('bomba.udf', buffer.getvalue())


# --- uploads -----------------------------------------------------------------

def _upload(client, name='dilekce.txt', data=b'Kira bedelinin tespiti talebidir.', **extra):
    return client.post(UPLOADS, {'file': SimpleUploadedFile(name, data), **extra}, format='multipart')


def test_upload_stores_the_file_privately_and_extracts_its_text(auth_client, user, media_root):
    response = _upload(auth_client, 'Dava Dilekçesi.docx', _docx('Kira bedelinin tespiti talebidir.'))

    assert response.status_code == 201
    body = response.json()
    assert (body['title'], body['original_name'], body['text_status']) == ('Dava Dilekçesi', 'Dava Dilekçesi.docx', 'ok')
    assert body['full_text'].startswith('Kira bedelinin tespiti talebidir.')
    document = UploadedDocument.objects.get()
    assert document.owner == user
    stored = media_root / document.file.name
    assert stored.exists() and str(user.id) in document.file.name
    assert 'Dava' not in document.file.name            # the user's file name is not used as a path


def test_a_scanned_or_corrupt_upload_is_kept_and_marked(auth_client):
    corrupt = _upload(auth_client, 'bozuk.pdf', b'not a pdf').json()
    assert (corrupt['text_status'], corrupt['full_text']) == ('failed', '')


@pytest.mark.parametrize('name,data,fragment', [
    ('resim.png', b'x', 'Yalnızca PDF'),
    ('buyuk.txt', b'x' * 2048, 'çok büyük'),
])
def test_upload_limits(auth_client, settings, name, data, fragment):
    settings.UPLOAD_MAX_BYTES = 1024
    response = _upload(auth_client, name, data)
    assert response.status_code == 400 and fragment in response.json()['file'][0]
    assert not UploadedDocument.objects.exists()


def test_upload_needs_a_file(auth_client):
    assert auth_client.post(UPLOADS, {}, format='multipart').status_code == 400


def test_upload_can_be_filed_under_own_matter_only(auth_client, user, other_user):
    mine, theirs = MatterFactory(owner=user), MatterFactory(owner=other_user)
    assert _upload(auth_client, matter=str(mine.id)).json()['matter'] == str(mine.id)
    assert _upload(auth_client, matter=str(theirs.id)).status_code == 400


def test_uploads_are_private_to_their_owner(auth_client, api_client, other_user):
    theirs = UploadedDocument.objects.create(owner=other_user, title='Gizli', original_name='g.txt',
                                             file=SimpleUploadedFile('g.txt', b'x'), full_text='gizli metin')
    assert auth_client.get(UPLOADS).json()['results'] == []
    for call in (auth_client.get, auth_client.delete):
        assert call(f'{UPLOADS}{theirs.id}/').status_code == 404
    assert auth_client.post(f'{UPLOADS}{theirs.id}/analyze/').status_code == 404
    assert auth_client.get(f'{UPLOADS}{theirs.id}/precedents/').status_code == 404
    assert auth_client.post('/api/v1/chat/sessions/', {'scope_upload': str(theirs.id)}, format='json').status_code == 400
    assert api_client.get(UPLOADS).status_code == 401


def test_deleting_an_upload_removes_the_stored_file(auth_client, media_root):
    upload_id = _upload(auth_client).json()['id']
    stored = media_root / UploadedDocument.objects.get().file.name
    assert stored.exists()
    assert auth_client.delete(f'{UPLOADS}{upload_id}/').status_code == 204
    assert not stored.exists() and not UploadedDocument.objects.exists()


def test_uploads_cannot_be_edited_after_the_fact(auth_client):
    upload_id = _upload(auth_client).json()['id']
    assert auth_client.patch(f'{UPLOADS}{upload_id}/', {'full_text': 'değişti'}, format='json').status_code == 405


def test_parse_analysis_reads_summary_and_dated_events():
    summary, chronology = parse_analysis(
        'ÖZET: Davacı alacağını talep etmektedir.\nKRONOLOJİ:\n- 14.03.2023: İhtarname gönderildi\n'
        '- 02.05.2023 — Dava açıldı\n\nAçıklama satırı')
    assert summary == 'Davacı alacağını talep etmektedir.'
    assert chronology == [{'date': '14.03.2023', 'event': 'İhtarname gönderildi'},
                          {'date': '02.05.2023', 'event': 'Dava açıldı'}]
    assert parse_analysis('ÖZET: Yalnız özet.\nKRONOLOJİ:')[1] == []


def test_analyze_generates_summary_and_chronology_once(auth_client, llm):
    upload_id = _upload(auth_client, data='14.03.2023 tarihinde ihtarname gönderilmiştir.'.encode()).json()['id']
    llm.reply = 'ÖZET: İhtarname gönderilmiştir.\nKRONOLOJİ:\n- 14.03.2023: İhtarname gönderildi'

    first = auth_client.post(f'{UPLOADS}{upload_id}/analyze/').json()
    auth_client.post(f'{UPLOADS}{upload_id}/analyze/')

    assert first['summary'] == 'İhtarname gönderilmiştir.'
    assert first['chronology'] == [{'date': '14.03.2023', 'event': 'İhtarname gönderildi'}]
    assert first['analyzed_at'] and len(llm.calls) == 1


def test_analyze_refuses_a_document_with_no_text_and_reports_provider_failures(auth_client, llm):
    unreadable = _upload(auth_client, 'bozuk.pdf', b'not a pdf').json()['id']
    assert auth_client.post(f'{UPLOADS}{unreadable}/analyze/').status_code == 400

    readable = _upload(auth_client).json()['id']
    llm.reply = ProviderError('down', 'unavailable')
    assert auth_client.post(f'{UPLOADS}{readable}/analyze/').status_code == 503
    assert UploadedDocument.objects.get(id=readable).analyzed_at is None


def test_key_terms_are_the_documents_frequent_meaningful_words():
    text = 'Kamulaştırma bedelinin tespiti davasıdır. Kamulaştırma bedeli düşük belirlenmiştir. ' * 5 + 've ile bir bu'
    terms = key_terms(text).split()
    assert terms[0] == 'kamulastirma' and 'bedelinin' in terms and 've' not in terms


def test_precedents_for_an_upload_come_from_the_index(auth_client):
    DocumentFactory(title='İlgili karar', full_text='Kamulaştırma bedelinin tespiti davasında bilirkişi raporu alınmalıdır.')
    DocumentFactory(title='İlgisiz karar', full_text='Boşanma davasında velayet düzenlemesi.')
    upload_id = _upload(auth_client, data=('Kamulaştırma bedelinin tespiti talebimizdir. Kamulaştırma bedeli '
                                           'eksik hesaplanmıştır. ' * 4).encode()).json()['id']

    body = auth_client.get(f'{UPLOADS}{upload_id}/precedents/').json()

    assert 'kamulastirma' in body['query']
    assert body['results'][0]['title'] == 'İlgili karar'


def test_a_chat_about_an_upload_answers_from_it_and_masks_identifiers(llm, user):
    upload = UploadedDocument.objects.create(
        owner=user, title='Sözleşme', original_name='s.txt', file=SimpleUploadedFile('s.txt', b'x'),
        full_text='Kiracı Ali Veli, T.C. kimlik no 12345678901, aylık 5.000 TL kira öder.')
    llm.reply = 'Aylık kira 5.000 TL [1.1].'

    events = list(stream_answer('kira ne kadar', scope_upload=upload))

    sent = llm.calls[0][1]
    assert 'aylık 5.000 TL kira öder' in sent and '12345678901' not in sent
    done = events[-1]
    assert done['citations'][0]['title'] == 'Sözleşme' and done['citations'][0]['doc_type'] == 'case_document'
    assert done['verification']['status'] == 'ok'


def test_a_chat_about_an_upload_with_no_text_says_nothing_was_found(llm, user):
    upload = UploadedDocument.objects.create(owner=user, title='Tarama', original_name='t.pdf',
                                             file=SimpleUploadedFile('t.pdf', b'x'), text_status='empty')
    assert list(stream_answer('ne diyor', scope_upload=upload))[-1]['grounded'] is False
    assert llm.calls == []


# --- drafting ----------------------------------------------------------------

def test_a_draft_starts_as_its_template_filled_in(auth_client, user):
    PetitionTemplateFactory()
    matter = MatterFactory(owner=user)
    response = auth_client.post(DRAFTS, {
        'title': 'Yılmaz — dava dilekçesi', 'template': 'dava_dilekcesi', 'matter': str(matter.id),
        'values': {'mahkeme_adi': 'İstanbul 3. Sulh Hukuk Mahkemesi'},
    }, format='json')

    assert response.status_code == 201
    body = response.json()
    assert body['body'] == 'İstanbul 3. Sulh Hukuk Mahkemesi — DAVACI: [davaci_adi]'   # the gap stays visible
    draft = Draft.objects.get()
    assert (draft.owner, draft.matter, draft.values) == (user, matter, {'mahkeme_adi': 'İstanbul 3. Sulh Hukuk Mahkemesi'})


def test_a_draft_can_be_started_blank_edited_listed_and_deleted(auth_client):
    created = auth_client.post(DRAFTS, {'title': 'Boş taslak'}, format='json').json()
    assert created['body'] == ''
    updated = auth_client.patch(f'{DRAFTS}{created["id"]}/', {'body': 'Yeni metin', 'title': 'Adı değişti'}, format='json')
    assert updated.json()['body'] == 'Yeni metin'
    assert [d['title'] for d in auth_client.get(DRAFTS).json()['results']] == ['Adı değişti']
    assert auth_client.delete(f'{DRAFTS}{created["id"]}/').status_code == 204


def test_drafts_are_private_and_cannot_be_filed_under_another_users_matter(auth_client, other_user, api_client):
    theirs = Draft.objects.create(owner=other_user, title='Gizli', body='gizli')
    assert auth_client.get(f'{DRAFTS}{theirs.id}/').status_code == 404
    assert auth_client.get(f'{DRAFTS}{theirs.id}/export/').status_code == 404
    response = auth_client.post(DRAFTS, {'title': 'x', 'matter': str(MatterFactory(owner=other_user).id)}, format='json')
    assert response.status_code == 400
    assert api_client.get(DRAFTS).status_code == 401


def test_precedent_suggestions_come_with_a_ready_citation_line(auth_client):
    DocumentFactory(title='Tahliye', court_chamber='6. Hukuk Dairesi', esas_no='2022/1841', karar_no='2023/2210',
                    decision_date=date(2023, 3, 14), full_text='Kiracının temerrüdü nedeniyle tahliye.')
    body = auth_client.post(f'{DRAFTS}suggest_precedents/', {'query': 'kiracının temerrüdü tahliye'}, format='json').json()
    assert body['results'][0]['citation_line'] == 'Yargıtay 6. Hukuk Dairesi, 14.03.2023 tarihli, E. 2022/1841, K. 2023/2210'


def test_precedent_suggestions_are_court_decisions_only(auth_client):
    DocumentFactory(title='Karar', full_text='Kiracının temerrüdü nedeniyle tahliye.')
    DocumentFactory(title='Kanun maddesi', doc_type='legislation', full_text='Kiracının temerrüdü: kiracı tahliye edilir.')
    body = auth_client.post(f'{DRAFTS}suggest_precedents/', {'query': 'kiracının temerrüdü tahliye'}, format='json').json()
    assert [row['title'] for row in body['results']] == ['Karar']
    assert auth_client.post(f'{DRAFTS}suggest_precedents/', {'query': ' '}, format='json').status_code == 400


def test_citation_line_does_not_repeat_a_court_already_named_in_the_chamber():
    emsal = SourceFactory(key='tr-emsal', name='Bölge Adliye ve İlk Derece Mahkemeleri (UYAP Emsal)')
    doc = DocumentFactory(source=emsal, court_chamber='İstanbul Bölge Adliye Mahkemesi 3. Hukuk Dairesi',
                          esas_no='2024/689', karar_no='2024/693', decision_date=None)
    assert drafting.citation_line(doc) == 'Bölge Adliye ve İlk Derece Mahkemeleri (UYAP Emsal) İstanbul Bölge Adliye Mahkemesi 3. Hukuk Dairesi, E. 2024/689, K. 2024/693'


def test_an_ai_written_section_is_grounded_checked_and_free_of_passage_labels(auth_client, llm):
    DocumentFactory(title='Tahliye', court_chamber='6. Hukuk Dairesi', esas_no='2022/1841', karar_no='2023/2210',
                    full_text='Kiracının temerrüdü nedeniyle tahliye kararı verilmiştir.')
    llm.reply = ('1. Davalı kiracı kira bedelini ödememiştir [1.1].\n'
                 '2. Yargıtay 6. Hukuk Dairesi E. 2022/1841 sayılı kararı ile 2019/4455 sayılı karar bu yöndedir.')

    response = auth_client.post(f'{DRAFTS}draft_section/', {
        'facts': 'Kiracı üç aydır kira bedelini ödememektedir, ihtarname gönderilmiştir.', 'request': 'Tahliye',
    }, format='json')

    body = response.json()
    assert '[1.1]' not in body['text'] and body['text'].startswith('1. Davalı kiracı kira bedelini ödememiştir.')
    assert [i['text'] for i in body['verification']['issues']] == ['2019/4455']   # the invented one, not the real one
    assert body['sources'][0]['ref'] == '6. Hukuk Dairesi E.2022/1841 K.2023/2210'
    system, sent = llm.calls[0]
    assert 'uydurma' in system and 'OLAY ÖZETİ' in sent and 'Kiracının temerrüdü nedeniyle tahliye' in sent


def test_draft_section_needs_some_facts_and_a_working_provider(auth_client, llm):
    assert auth_client.post(f'{DRAFTS}draft_section/', {'facts': 'kısa'}, format='json').status_code == 400
    llm.reply = ProviderError('down', 'timeout')
    response = auth_client.post(f'{DRAFTS}draft_section/', {'facts': 'Yeterince uzun bir olay özeti buradadır.'}, format='json')
    assert response.status_code == 503


# --- export ------------------------------------------------------------------

BODY = 'İSTANBUL 3. SULH HUKUK MAHKEMESİ SAYIN HÂKİMLİĞİ\'NE\n\nDAVACI: Ayşe Yılmaz\n\nAÇIKLAMALAR:\n1. Kiracı ödememiştir.'


@pytest.fixture
def draft(user):
    return Draft.objects.create(owner=user, title='Yılmaz — Dava Dilekçesi', body=BODY)


def test_word_export_contains_the_draft_line_for_line(auth_client, draft):
    response = auth_client.get(f'{DRAFTS}{draft.id}/export/', {'type': 'docx'})
    assert response.status_code == 200
    assert response['Content-Type'].endswith('wordprocessingml.document')
    assert "filename*=UTF-8''Y%C4%B1lmaz%20%20Dava%20Dilek%C3%A7esi.docx" in response['Content-Disposition']
    document = docx.Document(io.BytesIO(response.content))
    assert [p.text for p in document.paragraphs] == BODY.split('\n')


def test_udf_export_is_a_zip_whose_paragraphs_tile_the_text_exactly(auth_client, draft):
    response = auth_client.get(f'{DRAFTS}{draft.id}/export/', {'type': 'udf'})
    assert extract_udf_text(response.content) == BODY

    import re

    xml = zipfile.ZipFile(io.BytesIO(response.content)).read('content.xml').decode('utf-8')
    spans = [(int(a), int(b)) for a, b in re.findall(r'startOffset="(\d+)" length="(\d+)"', xml)]
    text = BODY + '\n'
    assert len(spans) == len(BODY.split('\n'))
    assert spans[0][0] == 0 and all(a[0] + a[1] == b[0] for a, b in zip(spans, spans[1:]))
    assert spans[-1][0] + spans[-1][1] == len(text)   # no gap, no overlap, nothing past the end
    assert [text[start:start + length].rstrip('\n') for start, length in spans] == BODY.split('\n')


def test_udf_export_survives_text_that_would_end_a_cdata_block():
    assert extract_udf_text(drafting.to_udf('önce ]]> sonra')) == 'önce ]]> sonra'


def test_text_export_and_unknown_types(auth_client, draft):
    assert auth_client.get(f'{DRAFTS}{draft.id}/export/', {'type': 'txt'}).content.decode('utf-8') == BODY
    assert auth_client.get(f'{DRAFTS}{draft.id}/export/', {'type': 'exe'}).status_code == 400


# --- deadline reminders ------------------------------------------------------

def _due_in(days, **kwargs):
    return DeadlineFactory(due_date=timezone.localdate() + timedelta(days=days), **kwargs)


def test_reminders_go_out_on_the_offsets_and_on_the_day(user):
    matter = MatterFactory(owner=user, title='Yılmaz dosyası')
    week = _due_in(7, owner=user, title='İstinaf süresi', reminder_offsets=[30, 7, 1], matter=matter)
    today = _due_in(0, owner=user, title='Bugün biten', reminder_offsets=[7])
    _due_in(5, owner=user, title='Arada', reminder_offsets=[30, 7, 1])     # not on an offset
    _due_in(1, owner=user, title='Tamamlanan', status='done')              # nothing to remind
    _due_in(-1, owner=user, title='Geçmiş')                                # already past

    assert send_deadline_reminders() == 2

    assert sorted(m.subject for m in mail.outbox) == [
        'Süre hatırlatması: Bugün biten — bugün', 'Süre hatırlatması: İstinaf süresi — 7 gün sonra']
    message = next(m for m in mail.outbox if 'İstinaf' in m.subject)
    assert message.to == [user.email] and 'Yılmaz dosyası' in message.body and '/gorevler' in message.body
    assert 'kesin süre için ilgili mevzuatı' in message.body      # the caveat travels with every reminder
    notifications = Notification.objects.filter(owner=user, kind='deadline')
    assert notifications.count() == 2 and notifications.first().link == '/gorevler'
    assert {(r.deadline_id, r.offset_days) for r in DeadlineReminder.objects.all()} == {(week.id, 7), (today.id, 0)}


def test_a_reminder_is_sent_once_however_often_the_job_runs(user):
    _due_in(1, owner=user, reminder_offsets=[1])
    assert send_deadline_reminders() == 1
    assert send_deadline_reminders() == 0
    assert len(mail.outbox) == 1


def test_a_deadline_without_offsets_gets_the_default_ones(user):
    _due_in(1, owner=user, reminder_offsets=[])
    _due_in(7, owner=user, reminder_offsets=[])
    _due_in(3, owner=user, reminder_offsets=[])
    assert send_deadline_reminders() == 2


def test_each_owner_only_hears_about_their_own_deadlines(user, other_user):
    _due_in(1, owner=user, title='Benim', reminder_offsets=[1])
    _due_in(1, owner=other_user, title='Onun', reminder_offsets=[1])
    send_deadline_reminders()
    assert {m.to[0]: m.subject for m in mail.outbox} == {
        user.email: 'Süre hatırlatması: Benim — yarın', other_user.email: 'Süre hatırlatması: Onun — yarın'}
