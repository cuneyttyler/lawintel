"""AI Sohbet internals: what the model is sent, what is done with what it
returns, and what happens when a provider misbehaves. No test here calls a
real provider; `fake_llm` stands in for one."""

import json

import httpx
import pytest
import respx

from apps.rag import providers
from apps.rag.masking import mask_identifiers
from apps.rag.models import AIProviderConfig, ChatMessage
from apps.rag.passages import MAX_CHARS, select_passages, split_passages
from apps.rag.providers import TRUNCATED, ProviderError
from apps.rag.services import (
    HISTORY_MAX_CHARS,
    build_sources,
    standalone_query,
    stream_answer,
    trim_history,
)
from apps.rag.verification import verify_answer
from apps.uyap.models import CaseDocumentSync

from .factories import CaseFileFactory, ChatSessionFactory, DocumentFactory, MatterFactory, SourceFactory, SourceTypeFactory

SESSIONS = '/api/v1/chat/sessions/'


def _events(response):
    body = b''.join(response.streaming_content).decode('utf-8')
    return [json.loads(frame[len('data: '):]) for frame in body.strip().split('\n\n')]


@pytest.fixture
def provider_config(db):
    config = AIProviderConfig(provider='anthropic', model='test-model')
    config.set_api_key('sk-test-key')
    config.save()
    return config


@pytest.fixture
def fake_llm(monkeypatch, provider_config):
    """Replaces the provider. `fake_llm.reply` is what it answers (a string,
    a list of chunks, or an exception to raise); `fake_llm.calls` records
    what it was sent."""
    class Fake:
        reply = 'Kiracı temerrüde düşer [1.1].'
        calls: list = []

    def stream_chat(provider, api_key, model, system, messages):
        Fake.calls.append({'provider': provider, 'api_key': api_key, 'model': model,
                           'system': system, 'messages': messages})
        reply = Fake.reply(messages) if callable(Fake.reply) else Fake.reply
        if isinstance(reply, Exception):
            raise reply
        for chunk in ([reply] if isinstance(reply, str) else reply):
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk

    Fake.calls = []
    Fake.reply = 'Kiracı temerrüde düşer [1.1].'
    monkeypatch.setattr('apps.rag.providers.stream_chat', stream_chat)
    return Fake


# --- passages ----------------------------------------------------------------

def test_passages_cover_the_document_in_order_without_overlap():
    text = '\n\n'.join(f'Paragraf {i}. ' + 'Kira sözleşmesi hakkında bir cümle. ' * 12 for i in range(8))
    passages = split_passages(text)

    assert len(passages) > 3
    assert all(p.text == text[p.start:p.end].strip() for p in passages)
    assert all(a.end <= b.start for a, b in zip(passages, passages[1:]))
    assert all(len(p.text) <= MAX_CHARS for p in passages)
    assert passages[0].start == 0 and passages[-1].end == len(text)


def test_a_paragraph_with_no_breaks_is_still_cut_to_size():
    passages = split_passages('x' * 5000)
    assert len(passages) >= 4 and all(len(p.text) <= MAX_CHARS for p in passages)


def test_short_and_empty_documents():
    assert split_passages('') == []
    assert [p.text for p in split_passages('Tek cümle.')] == ['Tek cümle.']


def test_the_passage_that_answers_the_question_is_found_wherever_it_is():
    filler = 'Dosya kapsamı incelendi. Taraf vekilleri dinlendi. ' * 30
    needle = 'Kiracı temerrüde düşerse kiraya veren sözleşmeyi feshedebilir.'
    text = f'{filler}\n\n{filler}\n\n{needle}\n\n{filler}'

    chosen = select_passages(text, 'kiracının temerrüdü halinde fesih', budget_chars=2000, max_passages=2)

    assert any(needle in p.text for p in chosen)
    assert [p.start for p in chosen] == sorted(p.start for p in chosen)  # document order
    assert sum(len(p.text) for p in chosen) <= 2000 + MAX_CHARS


def test_passage_selection_respects_the_limits():
    text = '\n\n'.join('Kira bedeli tahliye fesih. ' * 30 for _ in range(10))
    assert len(select_passages(text, 'kira', budget_chars=100_000, max_passages=3)) == 3
    assert len(select_passages(text, 'kira', budget_chars=10, max_passages=3)) == 1  # always at least one


def test_a_document_sharing_no_word_with_the_question_gives_its_opening():
    text = 'Giriş bölümü burada.\n\n' + 'Devam eden metin. ' * 100
    chosen = select_passages(text, 'kamulaştırma', budget_chars=1500, max_passages=2)
    assert chosen[0].start == 0


# --- the sources block -------------------------------------------------------

@pytest.mark.django_db
def test_sources_are_numbered_and_passages_labelled():
    law = DocumentFactory(
        title='Türk Borçlar Kanunu', doc_type='legislation', court_chamber='', esas_no='', karar_no='',
        source=SourceFactory(key='tr-mevzuat', name='Mevzuat', source_type=SourceTypeFactory(key='legislation')),
        full_text='Madde 315 - Kiracı temerrüde düşerse kiraya veren süre verir.',
    )
    decision = DocumentFactory(title='Tahliye kararı', court_chamber='6. Hukuk Dairesi', esas_no='2022/1841',
                               karar_no='2023/2210', full_text='Kiracının temerrüdü nedeniyle tahliye.')

    block, citations = build_sources([law, decision], 'kiracı temerrüt')

    assert '[1] Türk Borçlar Kanunu — Mevzuat Bilgi Sistemi — Mevzuat' in block
    assert '[1.1] Madde 315 - Kiracı temerrüde düşerse' in block
    assert '[2] Tahliye kararı — Yargıtay — Mahkeme kararı — 6. Hukuk Dairesi E.2022/1841 K.2023/2210' in block
    assert [c['index'] for c in citations] == [1, 2]
    assert citations[1]['ref'] == '6. Hukuk Dairesi E.2022/1841 K.2023/2210'
    passage = citations[1]['passages'][0]
    assert passage['label'] == '2.1'
    assert decision.full_text[passage['start']:passage['end']] == passage['text']


@pytest.mark.django_db
def test_a_pinned_document_gets_a_larger_share():
    doc = DocumentFactory(full_text='\n\n'.join(f'Bölüm {i}. ' + 'kira ' * 150 for i in range(12)))
    _, general = build_sources([doc], 'kira')
    _, pinned = build_sources([doc], 'kira', pinned=True)
    assert len(pinned[0]['passages']) > len(general[0]['passages'])


# --- masking -----------------------------------------------------------------

@pytest.mark.parametrize('text,expected', [
    ('T.C. Kimlik No: 12345678901 olan davacı', 'T.C. Kimlik No: [TC KİMLİK NO] olan davacı'),
    ('IBAN: TR33 0006 1005 1978 6457 8413 26', 'IBAN: [IBAN]'),
    ('TR330006100519786457841326 hesabına', '[IBAN] hesabına'),
    ('Tel: 0532 123 45 67', 'Tel: [TELEFON]'),
    ('+90 (532) 123-45-67 numaralı hat', '[TELEFON] numaralı hat'),
    ('ayse.yilmaz@example.com.tr adresine', '[E-POSTA] adresine'),
])
def test_identifiers_are_masked(text, expected):
    assert mask_identifiers(text) == expected


@pytest.mark.parametrize('text', [
    '150.000 TL alacak', 'E.2021/7042 K.2022/567', '6098 sayılı Kanun md. 315', '14.03.2023 tarihli karar',
    'Dosya No: 2026/101',
])
def test_ordinary_legal_numbers_are_left_alone(text):
    assert mask_identifiers(text) == text


@pytest.mark.django_db
def test_private_case_documents_are_masked_for_the_model_but_not_for_the_user(fake_llm, user):
    case_file = CaseFileFactory(owner=user)
    CaseDocumentSync.objects.create(case_file=case_file, uyap_evrak_id='e1', title='Dava Dilekçesi',
                                    full_text='Davacının T.C. kimlik numarası 12345678901, telefonu 0532 123 45 67.')
    matter = MatterFactory(owner=user, case_file=case_file)

    events = list(stream_answer('davacı kim', scope_matter=matter))

    sent = fake_llm.calls[0]['messages'][-1]['content']
    assert '12345678901' not in sent and '0532 123 45 67' not in sent
    assert '[TC KİMLİK NO]' in sent and '[TELEFON]' in sent
    shown = next(e for e in events if e['type'] == 'sources')['citations'][0]['passages'][0]['text']
    assert '12345678901' in shown


@pytest.mark.django_db
def test_public_decisions_are_sent_as_published(fake_llm):
    DocumentFactory(title='Karar', full_text='Davacı 12345678901 kimlik numaralı kişidir, kira alacağı.')
    list(stream_answer('kira alacağı'))
    assert '12345678901' in fake_llm.calls[0]['messages'][-1]['content']


# --- verification ------------------------------------------------------------

CITATIONS = [
    {'index': 1, 'title': 'Türk Borçlar Kanunu', 'ref': '',
     'passages': [{'label': '1.1', 'text': '6098 sayılı Kanun madde 315: kiracı temerrüde düşerse süre verilir.'}]},
    {'index': 2, 'title': 'Tahliye kararı', 'ref': '6. Hukuk Dairesi E.2022/1841 K.2023/2210',
     'passages': [{'label': '2.1', 'text': 'İhtarın tebliği araştırılmalıdır.'},
                  {'label': '2.2', 'text': 'Bozma kararı verilmiştir.'}]},
]


def _issue_types(answer, citations=CITATIONS, **kwargs):
    return [i['type'] for i in verify_answer(answer, citations, **kwargs)['issues']]


def test_an_answer_citing_only_what_it_was_given_passes():
    result = verify_answer(
        '6098 sayılı Kanun m. 315 uyarınca süre verilir [1.1]. Yargıtay 2022/1841 E. sayılı kararında ihtarın '
        'tebliğinin araştırılmasını istemiştir [2.1] ve kararı bozmuştur [2.2].', CITATIONS)
    assert result == {'status': 'ok', 'issues': [], 'cited': ['1.1', '2.1', '2.2']}


def test_whole_source_markers_are_accepted():
    assert verify_answer('Süre verilir [1].', CITATIONS)['cited'] == ['1']


@pytest.mark.parametrize('answer,issue,text', [
    ('Süre verilir [3.1].', 'unknown_marker', '[3.1]'),                      # no third source
    ('Süre verilir [2.5].', 'unknown_marker', '[2.5]'),                      # no fifth passage
    ('Yargıtay 2019/4455 E. sayılı kararında aynı sonuca varmıştır [2.1].', 'unverified_case_number', '2019/4455'),
    ('4857 sayılı Kanun da uygulanır [1.1].', 'unverified_law_number', '4857 sayılı'),
    ('TBK m. 344 uyarınca bedel belirlenir [1.1].', 'unverified_article', 'madde 344'),
    ('344. madde uyarınca bedel belirlenir [1.1].', 'unverified_article', 'madde 344'),
    ("Kanun'un 344'üncü maddesi uygulanır [1.1].", 'unverified_article', 'madde 344'),
    ('Kiracı temerrüde düşerse süre verilir.', 'no_citations', ''),
])
def test_a_reference_that_is_not_in_the_sources_is_reported(answer, issue, text):
    result = verify_answer(answer, CITATIONS)
    assert result['status'] == 'issues'
    assert (issue, text) in [(i['type'], i['text']) for i in result['issues']]


def test_each_problem_is_reported_once():
    assert _issue_types('2019/4455 sayılı karar [2.1]; yine 2019/4455 [2.1] ve [9] ile [9].') == [
        'unknown_marker', 'unverified_case_number']


def test_numbers_that_are_not_references_are_not_flagged():
    answer = 'Davacı 150.000 TL ister, 14.03.2023 tarihinde 30 gün süre verilmiştir, oran %20 olur [2.1].'
    assert verify_answer(answer, CITATIONS)['status'] == 'ok'


def test_an_ungrounded_reply_is_not_required_to_cite():
    assert _issue_types('Kaynak bulamadım.', [], grounded=False) == []


# --- conversation ------------------------------------------------------------

def test_history_keeps_the_most_recent_turns_within_the_budget():
    history = [{'role': 'user' if i % 2 == 0 else 'assistant', 'content': f'mesaj {i} ' + 'x' * 1500}
               for i in range(20)]
    kept = trim_history(history)
    assert sum(len(m['content']) for m in kept) <= HISTORY_MAX_CHARS
    assert kept[-1]['content'].startswith('mesaj 19')
    assert kept[0]['role'] == 'user'


def test_history_is_cleaned_into_strict_alternation():
    kept = trim_history([
        {'role': 'assistant', 'content': 'başta asistan olamaz'},
        {'role': 'user', 'content': 'cevapsız kalan soru'},
        {'role': 'user', 'content': 'sonraki soru'},
        {'role': 'assistant', 'content': 'cevap'},
        {'role': 'system', 'content': 'geçersiz rol'},
        {'role': 'user', 'content': '   '},
    ])
    assert kept == [{'role': 'user', 'content': 'sonraki soru'}, {'role': 'assistant', 'content': 'cevap'}]


def test_history_of_nothing():
    assert trim_history(None) == [] and trim_history([]) == []


HISTORY = [{'role': 'user', 'content': 'Kiracı kirayı ödemezse ne olur?'},
           {'role': 'assistant', 'content': 'Temerrüde düşer [1.1].'}]


def test_a_first_question_is_searched_as_asked(fake_llm):
    assert standalone_query('Kira artışı nasıl hesaplanır?', [], ('anthropic', 'k', 'm')) == 'Kira artışı nasıl hesaplanır?'
    assert fake_llm.calls == []


def test_a_follow_up_is_rewritten_into_a_standalone_query(fake_llm):
    fake_llm.reply = '"kiracının temerrüdü halinde ihtar süresi"'
    query = standalone_query('Peki süre ne kadar?', HISTORY, ('anthropic', 'k', 'm'))
    assert query == 'kiracının temerrüdü halinde ihtar süresi'
    assert 'Peki süre ne kadar?' in fake_llm.calls[0]['messages'][0]['content']
    assert 'Kiracı kirayı ödemezse' in fake_llm.calls[0]['messages'][0]['content']


@pytest.mark.parametrize('reply', [
    ProviderError('down', 'unavailable'),
    '',
    'İlk satır.\nİkinci satır: model talimatı dinlemedi.',
    'çok uzun ' * 80,
])
def test_a_useless_rewrite_falls_back_to_the_previous_question_plus_this_one(fake_llm, reply):
    fake_llm.reply = reply
    query = standalone_query('Peki süre ne kadar?', HISTORY, ('anthropic', 'k', 'm'))
    assert query == 'Kiracı kirayı ödemezse ne olur? Peki süre ne kadar?'


def test_without_a_provider_a_follow_up_still_carries_the_topic():
    assert standalone_query('Peki süre?', HISTORY, None) == 'Kiracı kirayı ödemezse ne olur? Peki süre?'


# --- stream_answer -----------------------------------------------------------

@pytest.mark.django_db
def test_a_grounded_answer_end_to_end(fake_llm):
    doc = DocumentFactory(title='Tahliye kararı', full_text='Kiracı temerrüde düşerse sözleşme feshedilebilir.')
    fake_llm.reply = ['Kiracı temerrüde ', 'düşerse fesih mümkündür [1.1].']

    events = list(stream_answer('kiracı temerrüde düşerse', mode='professional'))

    assert [e['type'] for e in events] == ['retrieving', 'sources', 'token', 'token', 'done']
    done = events[-1]
    assert done['full_text'] == 'Kiracı temerrüde düşerse fesih mümkündür [1.1].'
    assert (done['grounded'], done['truncated']) == (True, False)
    assert done['verification'] == {'status': 'ok', 'issues': [], 'cited': ['1.1']}
    assert done['citations'][0]['document_id'] == str(doc.id)

    call = fake_llm.calls[0]
    assert (call['provider'], call['api_key'], call['model']) == ('anthropic', 'sk-test-key', 'test-model')
    assert 'tam atıflı' in call['system']                       # the professional mode instruction
    assert 'Verilmemiş bir etiket uydurma' in call['system']
    user_turn = call['messages'][-1]['content']
    assert user_turn.startswith('KAYNAKLAR:') and user_turn.endswith('SORU: kiracı temerrüde düşerse')
    assert '[1.1] Kiracı temerrüde düşerse sözleşme feshedilebilir.' in user_turn


@pytest.mark.django_db
def test_the_conversation_so_far_reaches_the_model(fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse otuz gün süre verilir.')
    fake_llm.reply = lambda messages: (
        'kiracı temerrüt süre' if 'ARAMA SORGUSU' in messages[-1]['content'] else 'Otuz gündür [1.1].')

    events = list(stream_answer('Peki süre ne kadar?', history=HISTORY))

    rewrite_call, answer_call = fake_llm.calls
    assert 'ARAMA SORGUSU' in rewrite_call['messages'][-1]['content']
    assert [m['role'] for m in answer_call['messages']] == ['user', 'assistant', 'user']
    assert answer_call['messages'][0]['content'] == 'Kiracı kirayı ödemezse ne olur?'
    assert answer_call['messages'][-1]['content'].endswith('SORU: Peki süre ne kadar?')
    assert events[-1]['full_text'] == 'Otuz gündür [1.1].'


@pytest.mark.django_db
def test_an_answer_citing_something_it_was_not_given_is_flagged(fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = 'Yargıtay 2019/4455 E. sayılı kararına göre süre otuz gündür [1.1] ve [4.2].'

    done = list(stream_answer('kiracı temerrüt'))[-1]

    assert done['verification']['status'] == 'issues'
    assert {i['type'] for i in done['verification']['issues']} == {'unknown_marker', 'unverified_case_number'}


@pytest.mark.django_db
def test_an_answer_cut_off_at_the_length_limit_says_so(fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ['Uzun bir yanıt [1.1]', TRUNCATED]

    events = list(stream_answer('kiracı temerrüt'))

    done = events[-1]
    assert done['truncated'] is True
    assert 'uzunluk sınırına' in done['full_text']
    assert events[-2] == {'type': 'token', 'text': done['full_text'][len('Uzun bir yanıt [1.1]'):]}


@pytest.mark.django_db
@pytest.mark.parametrize('kind,fragment', [
    ('auth', 'API anahtarını kabul etmedi'), ('rate_limit', 'kullanım sınırına'),
    ('billing', 'abonelik veya ödeme sorunu'),
    ('timeout', 'zamanında yanıt vermedi'), ('unavailable', 'geçici bir sorun'),
    ('bad_request', 'isteği reddetti'), ('unknown', 'beklenmeyen bir hata'),
])
def test_each_kind_of_provider_failure_gets_its_own_message(fake_llm, kind, fragment):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ProviderError('raw provider text with sk-secret', kind)

    events = list(stream_answer('kiracı temerrüt'))

    error = events[-1]
    assert [e['type'] for e in events] == ['retrieving', 'sources', 'error']
    assert error['kind'] == kind and fragment in error['message']
    assert 'sk-secret' not in error['message']   # the provider's raw text is not shown to users
    assert error['partial'] == ''


@pytest.mark.django_db
def test_a_failure_mid_answer_reports_what_had_arrived(fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ['Kiracı temerrüde ', ProviderError('connection reset', 'timeout')]
    error = list(stream_answer('kiracı temerrüt'))[-1]
    assert (error['type'], error['partial']) == ('error', 'Kiracı temerrüde ')


@pytest.mark.django_db
def test_an_unexpected_exception_is_contained(fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = RuntimeError('bug in a provider adapter')
    error = list(stream_answer('kiracı temerrüt'))[-1]
    assert (error['type'], error['kind']) == ('error', 'unknown')


@pytest.mark.django_db
def test_the_model_is_told_how_current_the_case_law_index_is(fake_llm):
    from django.utils import timezone

    source = SourceFactory()
    source.last_synced_at = timezone.now().replace(year=2026, month=10, day=1)
    source.save()
    DocumentFactory(source=source, full_text='Kiracı temerrüde düşerse süre verilir.')
    list(stream_answer('kiracı temerrüt'))
    assert '01.10.2026 itibarıyla' in fake_llm.calls[0]['system']


# --- the endpoint ------------------------------------------------------------

@pytest.mark.django_db
def test_endpoint_stores_the_answer_with_its_verification(auth_client, user, fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = 'Süre verilir [1.1], ayrıca 2019/4455 sayılı karar.'
    session = ChatSessionFactory(owner=user)

    events = _events(auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', {'question': 'kiracı temerrüt'}, format='json'))

    assert [e['type'] for e in events] == ['user_message', 'retrieving', 'sources', 'token', 'done', 'saved']
    assert events[-1]['incomplete'] is False
    message = ChatMessage.objects.get(session=session, role='assistant')
    assert message.incomplete is False
    assert message.verification['status'] == 'issues'
    assert message.verification['issues'][0]['text'] == '2019/4455'

    stored = auth_client.get(f'{SESSIONS}{session.id}/').json()['messages'][-1]
    assert stored['verification']['cited'] == ['1.1'] and stored['incomplete'] is False
    assert stored['citations'][0]['passages'][0]['label'] == '1.1'


@pytest.mark.django_db
def test_endpoint_sends_earlier_messages_as_history(auth_client, user, fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse otuz gün süre verilir.')
    session = ChatSessionFactory(owner=user)
    url = f'{SESSIONS}{session.id}/ask_stream/'

    fake_llm.reply = 'Temerrüde düşer [1.1].'
    b''.join(auth_client.post(url, {'question': 'Kiracı kirayı ödemezse ne olur?'}, format='json').streaming_content)
    fake_llm.calls.clear()
    fake_llm.reply = lambda messages: (
        'kiracı temerrüt süre' if 'ARAMA SORGUSU' in messages[-1]['content'] else 'Otuz gün [1.1].')
    b''.join(auth_client.post(url, {'question': 'Peki süre?'}, format='json').streaming_content)

    answer_call = fake_llm.calls[-1]
    assert [m['role'] for m in answer_call['messages']] == ['user', 'assistant', 'user']
    assert answer_call['messages'][1]['content'] == 'Temerrüde düşer [1.1].'
    assert session.messages.count() == 4


@pytest.mark.django_db
def test_endpoint_keeps_a_partial_answer_marked_incomplete(auth_client, user, fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ['Kiracı temerrüde ', ProviderError('connection reset', 'timeout')]
    session = ChatSessionFactory(owner=user)

    events = _events(auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', {'question': 'kiracı temerrüt'}, format='json'))

    error = next(e for e in events if e['type'] == 'error')
    assert set(error) == {'type', 'kind', 'message'}           # internals are not sent to the client
    assert events[-1] == {'type': 'saved', 'id': events[-1]['id'], 'incomplete': True}
    message = ChatMessage.objects.get(session=session, role='assistant')
    assert (message.content, message.incomplete, message.verification) == ('Kiracı temerrüde ', True, {})
    assert message.citations                                    # the sources it was drawing on are kept


@pytest.mark.django_db
def test_endpoint_stores_nothing_when_the_provider_fails_before_any_text(auth_client, user, fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ProviderError('invalid key', 'auth')
    session = ChatSessionFactory(owner=user)

    events = _events(auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', {'question': 'kiracı temerrüt'}, format='json'))

    assert events[-1]['type'] == 'error'
    assert list(session.messages.values_list('role', flat=True)) == ['user']


@pytest.mark.django_db
def test_a_client_that_leaves_mid_answer_still_gets_its_partial_answer_saved(auth_client, user, fake_llm):
    DocumentFactory(full_text='Kiracı temerrüde düşerse süre verilir.')
    fake_llm.reply = ['Birinci parça. ', 'İkinci parça. ', 'Üçüncü parça.']
    session = ChatSessionFactory(owner=user)

    response = auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', {'question': 'kiracı temerrüt'}, format='json')
    stream = iter(response.streaming_content)
    seen = b''
    while b'Birinci' not in seen:
        seen += next(stream)
    response._iterator.close()  # what the server does to the generator when the browser tab closes

    message = ChatMessage.objects.get(session=session, role='assistant')
    assert message.incomplete is True and message.content.startswith('Birinci parça.')


# --- provider adapters (HTTP level) ------------------------------------------

def _sse(*payloads) -> str:
    return ''.join(f'data: {p if isinstance(p, str) else json.dumps(p)}\n\n' for p in payloads)


MESSAGES = [{'role': 'user', 'content': 'soru 1'}, {'role': 'assistant', 'content': 'cevap 1'},
            {'role': 'user', 'content': 'soru 2'}]


@respx.mock
@pytest.mark.parametrize('provider,url', [
    ('openai', 'https://api.openai.com/v1/chat/completions'),
    ('mistral', 'https://api.mistral.ai/v1/chat/completions'),
])
def test_openai_style_providers_send_the_conversation_and_stream_text(provider, url):
    route = respx.post(url).mock(return_value=httpx.Response(200, text=_sse(
        {'choices': [{'delta': {'content': 'Mer'}}]},
        {'choices': [{'delta': {'content': 'haba'}, 'finish_reason': None}]},
        {'choices': [{'delta': {}, 'finish_reason': 'stop'}]},
        '[DONE]',
    )))
    chunks = list(providers.stream_chat(provider, 'sk-key', 'model-x', 'sistem', MESSAGES))

    assert chunks == ['Mer', 'haba']
    sent = json.loads(route.calls.last.request.content)
    assert sent['messages'] == [{'role': 'system', 'content': 'sistem'}, *MESSAGES]
    assert (sent['model'], sent['stream']) == ('model-x', True)
    assert route.calls.last.request.headers['Authorization'] == 'Bearer sk-key'


@respx.mock
def test_openai_style_truncation_is_reported():
    respx.post('https://api.mistral.ai/v1/chat/completions').mock(return_value=httpx.Response(200, text=_sse(
        {'choices': [{'delta': {'content': 'yarım'}, 'finish_reason': 'length'}]}, '[DONE]',
    )))
    assert list(providers.stream_chat('mistral', 'k', 'm', 's', MESSAGES)) == ['yarım', TRUNCATED]


@respx.mock
def test_google_maps_roles_and_streams_text():
    route = respx.post(url__regex=r'https://generativelanguage\.googleapis\.com/v1beta/models/gemini-x:streamGenerateContent.*').mock(
        return_value=httpx.Response(200, text=_sse(
            {'candidates': [{'content': {'parts': [{'text': 'Mer'}]}}]},
            {'candidates': [{'content': {'parts': [{'text': 'haba'}]}, 'finishReason': 'MAX_TOKENS'}]},
        )))
    chunks = list(providers.stream_chat('google', 'g-key', 'gemini-x', 'sistem', MESSAGES))

    assert chunks == ['Mer', 'haba', TRUNCATED]
    sent = json.loads(route.calls.last.request.content)
    assert [c['role'] for c in sent['contents']] == ['user', 'model', 'user']
    assert sent['systemInstruction'] == {'parts': [{'text': 'sistem'}]}


@respx.mock
@pytest.mark.parametrize('status,kind', [
    (401, 'auth'), (403, 'auth'), (402, 'billing'), (429, 'rate_limit'), (400, 'bad_request'), (404, 'bad_request'),
    (500, 'unavailable'), (503, 'unavailable'),
])
def test_http_errors_are_classified(status, kind):
    respx.post('https://api.openai.com/v1/chat/completions').mock(
        return_value=httpx.Response(status, json={'error': {'message': 'provider says no'}}))
    with pytest.raises(ProviderError) as raised:
        list(providers.stream_chat('openai', 'k', 'm', 's', MESSAGES))
    assert raised.value.kind == kind and 'provider says no' in str(raised.value)


@respx.mock
@pytest.mark.parametrize('error', [httpx.ConnectTimeout('slow'), httpx.ReadTimeout('slow'), httpx.ConnectError('refused')])
def test_network_failures_are_classified_as_timeouts(error):
    respx.post('https://api.mistral.ai/v1/chat/completions').mock(side_effect=error)
    with pytest.raises(ProviderError) as raised:
        list(providers.stream_chat('mistral', 'k', 'm', 's', MESSAGES))
    assert raised.value.kind == 'timeout'


def test_an_unknown_provider_is_refused():
    with pytest.raises(ProviderError):
        list(providers.stream_chat('not-a-provider', 'k', 'm', 's', MESSAGES))
    with pytest.raises(ProviderError):
        providers.list_models('not-a-provider', 'k')


@respx.mock
def test_complete_joins_the_stream_and_drops_the_truncation_marker():
    respx.post('https://api.mistral.ai/v1/chat/completions').mock(return_value=httpx.Response(200, text=_sse(
        {'choices': [{'delta': {'content': 'kısa '}}]},
        {'choices': [{'delta': {'content': 'sorgu'}, 'finish_reason': 'length'}]}, '[DONE]',
    )))
    assert providers.complete('mistral', 'k', 'm', 's', MESSAGES) == 'kısa sorgu'


def test_the_browser_test_stand_in_is_unreachable_unless_switched_on(settings):
    settings.AI_FAKE_PROVIDER = False
    with pytest.raises(ProviderError):
        list(providers.stream_chat('fake', '', 'fake', 's', MESSAGES))


def test_the_browser_test_stand_in_answers_deterministically(settings):
    settings.AI_FAKE_PROVIDER = True
    ask = [{'role': 'user', 'content': 'KAYNAKLAR:\n\n[1] x\n[1.1] y\n\nSORU: kira uydur'}]
    answer = ''.join(providers.stream_chat('fake', '', 'fake', 's', ask))
    assert '[1.1]' in answer and '2019/4455' in answer
    with pytest.raises(ProviderError):
        list(providers.stream_chat('fake', '', 'fake', 's', [{'role': 'user', 'content': 'SORU: hata ver'}]))
