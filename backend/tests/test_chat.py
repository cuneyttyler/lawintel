"""Chat sessions and the ask endpoint's contract. How an answer is retrieved
and generated is rebuilt in Phase 4 and tested there; here the generator is
replaced so the tests pin only what the endpoint itself does."""

import json

import pytest

from apps.rag.models import AIProviderConfig, ChatMessage, ChatSession
from apps.rag.services import stream_answer

from .factories import ChatSessionFactory, DocumentFactory, MatterFactory

pytestmark = pytest.mark.django_db

SESSIONS = '/api/v1/chat/sessions/'

CITATION = {'index': 1, 'document_id': 'd1', 'title': 'Karar', 'source': 'Yargıtay', 'url': '', 'ref': '', 'snippet': '…'}


def _events(response):
    body = b''.join(response.streaming_content).decode('utf-8')
    return [json.loads(frame[len('data: '):]) for frame in body.strip().split('\n\n')]


@pytest.fixture
def fake_answer(monkeypatch):
    """Replaces retrieval + generation with a fixed two-token answer and
    records the arguments the view passed in."""
    calls = []

    def fake(question, **kwargs):
        calls.append({'question': question, **kwargs})
        yield {'type': 'retrieving', 'stage': 'db'}
        yield {'type': 'sources', 'citations': [CITATION], 'grounded': True}
        yield {'type': 'token', 'text': 'Kiracı '}
        yield {'type': 'token', 'text': 'temerrüde düşer [1].'}
        yield {'type': 'done', 'grounded': True, 'full_text': 'Kiracı temerrüde düşer [1].', 'citations': [CITATION]}

    monkeypatch.setattr('apps.rag.views.stream_answer', fake)
    return calls


# --- sessions ----------------------------------------------------------------

def test_create_and_list_sessions(auth_client, user):
    created = auth_client.post(SESSIONS, {}, format='json')
    assert created.status_code == 201
    session = ChatSession.objects.get()
    assert (session.owner, session.scope_document, session.scope_matter) == (user, None, None)

    listed = auth_client.get(SESSIONS).json()
    rows = listed['results'] if isinstance(listed, dict) else listed
    assert [row['id'] for row in rows] == [str(session.id)]


def test_create_session_scoped_to_a_document_or_own_matter(auth_client, user):
    document = DocumentFactory()
    matter = MatterFactory(owner=user)
    by_doc = auth_client.post(SESSIONS, {'scope_document': str(document.id)}, format='json').json()
    by_matter = auth_client.post(SESSIONS, {'scope_matter': str(matter.id)}, format='json').json()
    assert by_doc['scope_document'] == str(document.id)
    assert by_matter['scope_matter'] == str(matter.id)


def test_session_detail_returns_messages_in_order(auth_client, user):
    session = ChatSessionFactory(owner=user)
    ChatMessage.objects.create(session=session, role='user', content='Soru?')
    ChatMessage.objects.create(session=session, role='assistant', content='Cevap.', citations=[CITATION])

    body = auth_client.get(f'{SESSIONS}{session.id}/').json()

    assert [(m['role'], m['content']) for m in body['messages']] == [('user', 'Soru?'), ('assistant', 'Cevap.')]
    assert body['messages'][1]['citations'] == [CITATION]


def test_rename_and_delete_session(auth_client, user):
    session = ChatSessionFactory(owner=user)
    assert auth_client.patch(f'{SESSIONS}{session.id}/', {'title': 'Kira'}, format='json').json()['title'] == 'Kira'
    assert auth_client.delete(f'{SESSIONS}{session.id}/').status_code == 204
    assert not ChatSession.objects.exists()


def test_sessions_require_authentication(api_client):
    assert api_client.get(SESSIONS).status_code == 401
    assert api_client.post(SESSIONS, {}, format='json').status_code == 401


# --- asking ------------------------------------------------------------------

def test_ask_streams_the_answer_and_saves_both_messages(auth_client, user, fake_answer):
    session = ChatSessionFactory(owner=user)
    response = auth_client.post(
        f'{SESSIONS}{session.id}/ask_stream/', {'question': '  Kiracı kirayı ödemezse ne olur?  '}, format='json',
    )

    assert response.status_code == 200
    assert response['Content-Type'] == 'text/event-stream'
    events = _events(response)
    assert [e['type'] for e in events] == ['user_message', 'retrieving', 'sources', 'token', 'token', 'done', 'saved']

    user_msg, assistant_msg = session.messages.order_by('created_at')
    assert (user_msg.role, user_msg.content) == ('user', 'Kiracı kirayı ödemezse ne olur?')
    assert (assistant_msg.role, assistant_msg.content) == ('assistant', 'Kiracı temerrüde düşer [1].')
    assert assistant_msg.citations == [CITATION]
    assert events[0]['id'] == str(user_msg.id)
    assert events[-1]['id'] == str(assistant_msg.id)


def test_first_question_becomes_the_session_title(auth_client, user, fake_answer):
    session = ChatSessionFactory(owner=user)
    long_question = 'Kira ' * 30
    b''.join(auth_client.post(
        f'{SESSIONS}{session.id}/ask_stream/', {'question': long_question}, format='json',
    ).streaming_content)
    session.refresh_from_db()
    assert session.title == long_question.strip()[:60]


def test_later_questions_do_not_change_the_title(auth_client, user, fake_answer):
    session = ChatSessionFactory(owner=user, title='İlk soru')
    b''.join(auth_client.post(
        f'{SESSIONS}{session.id}/ask_stream/', {'question': 'İkinci soru'}, format='json',
    ).streaming_content)
    session.refresh_from_db()
    assert session.title == 'İlk soru'


def test_ask_uses_the_users_default_mode_unless_one_is_given(auth_client, user, fake_answer):
    user.default_response_mode = 'professional'
    user.save()
    session = ChatSessionFactory(owner=user)
    url = f'{SESSIONS}{session.id}/ask_stream/'

    b''.join(auth_client.post(url, {'question': 'a'}, format='json').streaming_content)
    b''.join(auth_client.post(url, {'question': 'b', 'mode': 'plain'}, format='json').streaming_content)

    assert [call['mode'] for call in fake_answer] == ['professional', 'plain']


def test_ask_passes_the_sessions_scope_to_retrieval(auth_client, user, fake_answer):
    document = DocumentFactory()
    matter = MatterFactory(owner=user)
    for session in (ChatSessionFactory(owner=user, scope_document=document),
                    ChatSessionFactory(owner=user, scope_matter=matter)):
        b''.join(auth_client.post(
            f'{SESSIONS}{session.id}/ask_stream/', {'question': 'a'}, format='json',
        ).streaming_content)

    assert fake_answer[0]['scope_document'] == document and fake_answer[0]['scope_matter'] is None
    assert fake_answer[0]['country'] == 'TR'
    assert fake_answer[1]['scope_matter'] == matter and fake_answer[1]['scope_document'] is None


@pytest.mark.parametrize('payload', [{}, {'question': ''}, {'question': '   '}])
def test_ask_requires_a_question(auth_client, user, fake_answer, payload):
    session = ChatSessionFactory(owner=user)
    response = auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', payload, format='json')
    assert response.status_code == 400
    assert session.messages.count() == 0
    assert fake_answer == []


def test_a_failed_answer_keeps_the_question_but_saves_no_reply(auth_client, user, monkeypatch):
    def failing(question, **kwargs):
        yield {'type': 'sources', 'citations': [], 'grounded': True}
        yield {'type': 'error', 'message': 'Yanıt üretilirken bir hata oluştu.'}

    monkeypatch.setattr('apps.rag.views.stream_answer', failing)
    session = ChatSessionFactory(owner=user)
    events = _events(auth_client.post(f'{SESSIONS}{session.id}/ask_stream/', {'question': 'a'}, format='json'))

    assert [e['type'] for e in events] == ['user_message', 'sources', 'error']
    assert list(session.messages.values_list('role', flat=True)) == ['user']


# --- the two fixed replies ---------------------------------------------------

def test_no_matching_source_gives_the_fixed_refusal():
    events = list(stream_answer('kamulaştırma bedeli'))
    done = events[-1]
    assert (done['type'], done['grounded'], done['citations']) == ('done', False, [])
    assert 'bulamadım' in done['full_text']


def test_sources_found_but_no_provider_lists_them_without_an_answer(settings):
    settings.ANTHROPIC_API_KEY = ''
    assert not AIProviderConfig.objects.exists()
    document = DocumentFactory(title='Kira kararı', full_text='Kira sözleşmesinin feshi.')

    events = list(stream_answer('kira sözleşmesi'))

    done = events[-1]
    assert done['grounded'] is False
    assert 'yapılandırılmamış' in done['full_text']
    assert [c['document_id'] for c in done['citations']] == [str(document.id)]
    assert [e['stage'] for e in events if e['type'] == 'retrieving'] == ['db']  # found locally: no live stage


def test_document_scoped_chat_uses_only_that_document(settings):
    settings.ANTHROPIC_API_KEY = ''
    DocumentFactory(title='Başka', full_text='kira kira kira')
    pinned = DocumentFactory(title='Sabit', full_text='Bambaşka bir konu.')

    done = list(stream_answer('kira', scope_document=pinned))[-1]

    assert [c['title'] for c in done['citations']] == ['Sabit']
