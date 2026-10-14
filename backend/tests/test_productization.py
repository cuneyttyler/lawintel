"""Phase 7: e-mail verification, password reset and change, account
deletion, plans and monthly allowances, rate limits, citation reports,
calculators without an account."""

import json
import re
from datetime import date

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import emails, plans
from apps.accounts.models import UsageCounter, User
from apps.practice.models import FeeCalculation, Matter, UploadedDocument
from apps.rag.models import AIProviderConfig, ChatMessage, ChatSession, CitationReport
from apps.rag.providers import ProviderError

from .factories import ChatSessionFactory, DocumentFactory, MatterFactory

pytestmark = pytest.mark.django_db

AUTH = '/api/v1/auth/'
PASSWORD = 'correct-horse-battery'
NEW_PASSWORD = 'yepyeni-uzun-bir-parola'


def _link_params(message) -> dict:
    """The query parameters of the link in an e-mail."""
    query = re.search(r'https?://\S+\?(\S+)', message.body).group(1)
    return dict(pair.split('=', 1) for pair in query.split('&'))


def _login(email, password) -> APIClient:
    client = APIClient()
    response = client.post(f'{AUTH}login/', {'email': email, 'password': password}, format='json')
    assert response.status_code == 200, response.content
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.json()["access"]}')
    client.tokens = response.json()
    return client


def _use(user, kind, count):
    UsageCounter.objects.create(user=user, period_start=plans.current_period(), kind=kind, count=count)


def _used(user, kind) -> int:
    row = UsageCounter.objects.filter(user=user, period_start=plans.current_period(), kind=kind).first()
    return row.count if row else 0


# --- e-mail verification ------------------------------------------------------

def test_registering_sends_a_verification_link_that_verifies_the_address(api_client):
    body = api_client.post(f'{AUTH}register/', {
        'email': 'ayse@example.com', 'username': 'ayse', 'password': NEW_PASSWORD, 'accept_terms': True,
    }, format='json').json()
    assert body['user']['email_verified'] is False
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ['ayse@example.com']
    assert '/eposta-dogrula?token=' in mail.outbox[0].body

    token = _link_params(mail.outbox[0])['token']
    verified = api_client.post(f'{AUTH}verify-email/', {'token': token}, format='json')

    assert verified.status_code == 200 and verified.json() == {'email': 'ayse@example.com', 'verified': True}
    assert User.objects.get(email='ayse@example.com').email_verified_at is not None
    # Opening the link twice is not an error.
    assert api_client.post(f'{AUTH}verify-email/', {'token': token}, format='json').status_code == 200


@pytest.mark.parametrize('token', ['', 'uydurma', 'a:b:c'])
def test_a_forged_verification_token_is_refused(api_client, token):
    response = api_client.post(f'{AUTH}verify-email/', {'token': token}, format='json')
    assert response.status_code == 400 and 'geçersiz' in response.json()['detail']


def test_a_verification_token_expires(api_client, user, monkeypatch):
    token = emails.verification_token(user)
    monkeypatch.setattr(emails, 'VERIFY_MAX_AGE', -1)
    assert api_client.post(f'{AUTH}verify-email/', {'token': token}, format='json').status_code == 400
    user.refresh_from_db()
    assert user.email_verified_at is None


def test_a_token_for_another_users_address_does_not_verify_this_one(api_client, user, other_user):
    token = emails.verification_token(other_user)
    api_client.post(f'{AUTH}verify-email/', {'token': token}, format='json')
    user.refresh_from_db()
    assert user.email_verified_at is None


def test_resend_sends_again_only_while_unverified(auth_client, user):
    assert auth_client.post(f'{AUTH}resend-verification/').json() == {'sent': True}
    assert len(mail.outbox) == 1
    user.email_verified_at = timezone.now()
    user.save()
    assert auth_client.post(f'{AUTH}resend-verification/').json() == {'sent': False}
    assert len(mail.outbox) == 1


def test_the_address_cannot_be_changed_through_the_profile(auth_client, user):
    auth_client.patch(f'{AUTH}me/', {'email': 'baska@example.com'}, format='json')
    user.refresh_from_db()
    assert user.email != 'baska@example.com'


def test_ai_features_wait_for_verification_when_it_is_required(auth_client, user, settings):
    settings.EMAIL_VERIFICATION_REQUIRED = True
    session = ChatSessionFactory(owner=user)

    refused = auth_client.post(f'/api/v1/chat/sessions/{session.id}/ask_stream/', {'question': 'Kira?'}, format='json')

    assert refused.status_code == 403 and refused.json()['code'] == 'email_unverified'
    assert not ChatMessage.objects.exists() and _used(user, plans.CHAT) == 0

    # Storage is not a model call: uploading is still allowed.
    plans.consume(user, plans.UPLOAD)
    user.email_verified_at = timezone.now()
    user.save()
    plans.consume(user, plans.CHAT)


def test_registration_records_acceptance_of_the_terms_and_refuses_without_it(api_client, settings):
    settings.TERMS_VERSION = 'v-test'
    payload = {'email': 'ayse@example.com', 'username': 'ayse', 'password': NEW_PASSWORD}

    for refused in (payload, {**payload, 'accept_terms': False}):
        response = api_client.post(f'{AUTH}register/', refused, format='json')
        assert response.status_code == 400 and 'KVKK' in response.json()['accept_terms'][0]
    assert not User.objects.exists()

    assert api_client.post(f'{AUTH}register/', {**payload, 'accept_terms': True}, format='json').status_code == 201
    user = User.objects.get()
    assert user.terms_accepted_at is not None and user.terms_version == 'v-test'


def test_plans_are_public_and_carry_no_prices(api_client):
    body = api_client.get(f'{AUTH}plans/').json()
    assert [plan['key'] for plan in body['plans']] == ['free', 'pro', 'enterprise']
    assert body['plans'][0]['limits'][plans.CHAT] == 20 and body['plans'][2]['limits'][plans.CHAT] is None
    assert {kind['kind'] for kind in body['kinds']} == set(body['plans'][0]['limits'])


def test_a_rate_limit_refusal_is_worded_for_the_user(api_client, user, counting_cache, monkeypatch):
    _rates(monkeypatch, login='1/min')
    api_client.post(f'{AUTH}login/', {'email': user.email, 'password': 'x'}, format='json')
    body = api_client.post(f'{AUTH}login/', {'email': user.email, 'password': 'x'}, format='json').json()
    assert body['code'] == 'throttled' and 'yeniden deneyin' in body['detail'] and 0 < body['retry_after'] <= 61


# --- password reset -----------------------------------------------------------

def test_password_reset_by_e_mail(api_client, user):
    asked = api_client.post(f'{AUTH}password-reset/', {'email': user.email.upper()}, format='json')
    assert asked.status_code == 200 and len(mail.outbox) == 1
    params = _link_params(mail.outbox[0])

    done = api_client.post(f'{AUTH}password-reset/confirm/', {**params, 'password': NEW_PASSWORD}, format='json')

    assert done.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert user.email_verified_at is not None   # they could read the mailbox
    _login(user.email, NEW_PASSWORD)
    # The link works once.
    again = api_client.post(f'{AUTH}password-reset/confirm/', {**params, 'password': 'baska-uzun-bir-parola'}, format='json')
    assert again.status_code == 400


def test_password_reset_does_not_reveal_whether_an_address_has_an_account(api_client, user):
    known = api_client.post(f'{AUTH}password-reset/', {'email': user.email}, format='json')
    unknown = api_client.post(f'{AUTH}password-reset/', {'email': 'yok@example.com'}, format='json')
    blank = api_client.post(f'{AUTH}password-reset/', {}, format='json')

    assert known.status_code == unknown.status_code == blank.status_code == 200
    assert known.json() == unknown.json() == blank.json()
    assert len(mail.outbox) == 1


def test_password_reset_refuses_a_bad_link_and_a_weak_password(api_client, user):
    uid, token = emails.reset_credentials(user)
    bad_token = api_client.post(
        f'{AUTH}password-reset/confirm/', {'uid': uid, 'token': 'x-y', 'password': NEW_PASSWORD}, format='json')
    bad_uid = api_client.post(
        f'{AUTH}password-reset/confirm/', {'uid': '!!', 'token': token, 'password': NEW_PASSWORD}, format='json')
    weak = api_client.post(
        f'{AUTH}password-reset/confirm/', {'uid': uid, 'token': token, 'password': '12345'}, format='json')

    assert bad_token.status_code == bad_uid.status_code == 400
    assert weak.status_code == 400 and weak.json()['password']
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


# --- password change ----------------------------------------------------------

def test_changing_the_password_signs_other_sessions_out(user):
    here, elsewhere = _login(user.email, PASSWORD), _login(user.email, PASSWORD)

    changed = here.post(f'{AUTH}password-change/', {
        'current_password': PASSWORD, 'new_password': NEW_PASSWORD,
    }, format='json')

    assert changed.status_code == 200
    assert elsewhere.get(f'{AUTH}me/').status_code == 401       # the old token is dead
    assert here.get(f'{AUTH}me/').status_code == 401            # including this browser's old one
    here.credentials(HTTP_AUTHORIZATION=f'Bearer {changed.json()["access"]}')
    assert here.get(f'{AUTH}me/').status_code == 200            # the response carried a new one
    _login(user.email, NEW_PASSWORD)


def test_changing_the_password_needs_the_current_one_and_a_valid_new_one(user):
    client = _login(user.email, PASSWORD)
    wrong = client.post(f'{AUTH}password-change/', {
        'current_password': 'yanlis', 'new_password': NEW_PASSWORD}, format='json')
    weak = client.post(f'{AUTH}password-change/', {
        'current_password': PASSWORD, 'new_password': user.email}, format='json')

    assert wrong.status_code == 400 and wrong.json()['current_password']
    assert weak.status_code == 400 and weak.json()['new_password']
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


# --- account deletion ---------------------------------------------------------

def test_deleting_the_account_removes_its_data_and_files(user, other_user, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    client = _login(user.email, PASSWORD)
    MatterFactory(owner=user)
    kept = MatterFactory(owner=other_user)
    session = ChatSessionFactory(owner=user)
    answer = ChatMessage.objects.create(session=session, role='assistant', content='Yanıt.')
    client.post(f'/api/v1/chat/messages/{answer.id}/report/', {'note': 'yanlış'}, format='json')
    client.post('/api/v1/practice/uploads/', {'file': SimpleUploadedFile('not.txt', 'Bir metin.'.encode())})
    stored = UploadedDocument.objects.get().file.path
    assert open(stored, 'rb').read()

    wrong = client.delete(f'{AUTH}me/', {'password': 'yanlis'}, format='json')
    assert wrong.status_code == 400 and User.objects.filter(pk=user.pk).exists()

    assert client.delete(f'{AUTH}me/', {'password': PASSWORD}, format='json').status_code == 204

    assert not User.objects.filter(pk=user.pk).exists()
    assert list(Matter.objects.all()) == [kept]
    assert not ChatSession.objects.exists() and not UploadedDocument.objects.exists()
    assert not UsageCounter.objects.exists()
    with pytest.raises(FileNotFoundError):
        open(stored, 'rb')
    # The report outlives the account, without a name on it.
    report = CitationReport.objects.get()
    assert report.reporter is None and report.message is None and report.answer == 'Yanıt.'
    assert client.get(f'{AUTH}me/').status_code == 401


# --- plans and allowances -----------------------------------------------------

def test_periods_are_calendar_months():
    assert plans.current_period(date(2026, 10, 13)) == date(2026, 10, 1)
    assert plans.next_period(date(2026, 10, 1)) == date(2026, 11, 1)
    assert plans.next_period(date(2026, 12, 1)) == date(2027, 1, 1)


def test_consume_counts_up_to_the_limit_then_refuses(user, settings):
    settings.PLAN_LIMITS = {'free': {plans.CHAT: 2}}
    plans.consume(user, plans.CHAT)
    plans.consume(user, plans.CHAT)
    with pytest.raises(plans.QuotaExceeded) as refused:
        plans.consume(user, plans.CHAT)

    assert refused.value.status_code == 402 and refused.value.detail['code'] == 'quota_exceeded'
    assert _used(user, plans.CHAT) == 2


def test_last_months_use_does_not_count(user, settings):
    settings.PLAN_LIMITS = {'free': {plans.CHAT: 1}}
    UsageCounter.objects.create(user=user, period_start=date(2020, 1, 1), kind=plans.CHAT, count=1)
    plans.consume(user, plans.CHAT)
    assert _used(user, plans.CHAT) == 1


def test_plans_differ_and_enterprise_has_no_limit(user, settings):
    settings.PLAN_LIMITS = {'free': {plans.CHAT: 0}, 'pro': {plans.CHAT: 1}, 'enterprise': {plans.CHAT: None}}
    with pytest.raises(plans.QuotaExceeded):
        plans.consume(user, plans.CHAT)
    user.tier = 'pro'
    plans.consume(user, plans.CHAT)
    with pytest.raises(plans.QuotaExceeded):
        plans.consume(user, plans.CHAT)
    user.tier = 'enterprise'
    for _ in range(3):
        plans.consume(user, plans.CHAT)


def test_refund_never_goes_below_zero(user):
    plans.refund(user, plans.CHAT)
    plans.consume(user, plans.CHAT)
    plans.refund(user, plans.CHAT)
    plans.refund(user, plans.CHAT)
    assert _used(user, plans.CHAT) == 0


def test_usage_endpoint_reports_the_plan_and_what_is_left(auth_client, user, other_user):
    _use(user, plans.CHAT, 3)
    _use(other_user, plans.UPLOAD, 4)

    body = auth_client.get(f'{AUTH}usage/').json()

    assert body['plan'] == 'free'
    assert body['period_start'] == plans.current_period().isoformat()
    assert body['renews_on'] == plans.next_period(plans.current_period()).isoformat()
    by_kind = {item['kind']: item for item in body['items']}
    assert set(by_kind) == {plans.CHAT, plans.UPLOAD, plans.AI_DOCUMENT, plans.DRAFT_SECTION}
    assert (by_kind[plans.CHAT]['used'], by_kind[plans.CHAT]['limit']) == (3, 20)
    assert by_kind[plans.UPLOAD]['used'] == 0   # the other user's uploads are not this user's


def _events(response):
    body = b''.join(response.streaming_content).decode('utf-8')
    return [json.loads(frame[len('data: '):]) for frame in body.strip().split('\n\n')]


def _answering(monkeypatch, *events):
    monkeypatch.setattr('apps.rag.views.stream_answer', lambda question, **kwargs: iter(events))


def _ask(client, user):
    session = ChatSessionFactory(owner=user)
    return client.post(f'/api/v1/chat/sessions/{session.id}/ask_stream/', {'question': 'Kira?'}, format='json')


def test_an_answered_question_is_counted_and_the_allowance_ends(auth_client, user, monkeypatch, settings):
    settings.PLAN_LIMITS = {'free': {plans.CHAT: 1}}
    _answering(monkeypatch, {'type': 'done', 'grounded': True, 'full_text': 'Yanıt [1.1].', 'citations': []})

    _events(_ask(auth_client, user))
    refused = _ask(auth_client, user)

    assert _used(user, plans.CHAT) == 1
    assert refused.status_code == 402
    assert refused.json()['code'] == 'quota_exceeded' and 'hakkınız doldu' in refused.json()['detail']
    assert ChatMessage.objects.filter(role='user').count() == 1   # the refused question was not stored


@pytest.mark.parametrize('events', [
    # nothing relevant found, or no provider configured: a fixed reply, no model answer
    [{'type': 'done', 'grounded': False, 'full_text': 'Bulamadım.', 'citations': []}],
    # the provider failed before writing anything
    [{'type': 'error', 'message': 'x', 'kind': 'timeout', 'partial': ''}],
])
def test_a_question_that_got_no_answer_from_the_model_is_given_back(auth_client, user, monkeypatch, events):
    _answering(monkeypatch, *events)
    _events(_ask(auth_client, user))
    assert _used(user, plans.CHAT) == 0


def test_a_partial_answer_is_still_counted(auth_client, user, monkeypatch):
    _answering(monkeypatch, {'type': 'token', 'text': 'Yarım'},
               {'type': 'error', 'message': 'x', 'kind': 'timeout', 'partial': 'Yarım'})
    _events(_ask(auth_client, user))
    assert _used(user, plans.CHAT) == 1


@pytest.fixture
def llm(monkeypatch):
    config = AIProviderConfig(provider='anthropic', model='test-model')
    config.set_api_key('sk-test')
    config.save()

    class Fake:
        reply = 'ÖZET: Kısa özet.\nUYUŞMAZLIK: Kira.\nSONUÇ: Bozma'

    def stream_chat(provider, api_key, model, system, messages):
        if isinstance(Fake.reply, Exception):
            raise Fake.reply
        yield Fake.reply

    monkeypatch.setattr('apps.rag.providers.stream_chat', stream_chat)
    return Fake


def test_generating_a_summary_is_counted_once_and_reading_it_is_free(auth_client, user, other_user, llm, settings):
    settings.PLAN_LIMITS = {'free': {plans.AI_DOCUMENT: 1}}
    first, second = DocumentFactory(), DocumentFactory()

    assert auth_client.post(f'/api/v1/documents/{first.id}/summary/').status_code == 200
    assert auth_client.post(f'/api/v1/documents/{first.id}/summary/').status_code == 200   # stored: free
    assert _used(user, plans.AI_DOCUMENT) == 1
    assert auth_client.post(f'/api/v1/documents/{second.id}/summary/').status_code == 402

    # Someone else reading the stored summary pays nothing either.
    other = APIClient()
    other.force_authenticate(other_user)
    assert other.post(f'/api/v1/documents/{first.id}/summary/').status_code == 200
    assert _used(other_user, plans.AI_DOCUMENT) == 0


def test_a_failed_summary_is_not_counted(auth_client, user, llm):
    llm.reply = ProviderError('down', 'unavailable')
    assert auth_client.post(f'/api/v1/documents/{DocumentFactory().id}/summary/').status_code == 503
    assert _used(user, plans.AI_DOCUMENT) == 0


def test_uploads_and_their_analysis_are_counted(auth_client, user, llm, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.PLAN_LIMITS = {'free': {plans.UPLOAD: 1, plans.AI_DOCUMENT: 5}}

    def upload(name):
        return auth_client.post('/api/v1/practice/uploads/', {'file': SimpleUploadedFile(name, 'Bir metin.'.encode())})

    assert upload('zararli.exe').status_code == 400          # a refused file costs nothing
    assert _used(user, plans.UPLOAD) == 0
    created = upload('not.txt')
    assert created.status_code == 201
    assert upload('ikinci.txt').status_code == 402
    assert UploadedDocument.objects.count() == 1

    llm.reply = 'ÖZET: Özet.\nKRONOLOJİ:\n- 01.02.2023: Olay'
    url = f'/api/v1/practice/uploads/{created.json()["id"]}/analyze/'
    assert auth_client.post(url).status_code == 200
    assert auth_client.post(url).status_code == 200           # kept: not counted twice
    assert _used(user, plans.AI_DOCUMENT) == 1


def test_drafted_sections_are_counted_and_failures_given_back(auth_client, user, llm, settings):
    settings.PLAN_LIMITS = {'free': {plans.DRAFT_SECTION: 1}}
    url = '/api/v1/practice/drafts/draft_section/'
    payload = {'facts': 'Davalı kiracı üç aydır kira bedelini ödememektedir.', 'request': 'Tahliye'}

    llm.reply = ProviderError('down', 'unavailable')
    assert auth_client.post(url, payload, format='json').status_code == 503
    assert _used(user, plans.DRAFT_SECTION) == 0
    assert auth_client.post(url, {'facts': 'kısa'}, format='json').status_code == 400
    assert _used(user, plans.DRAFT_SECTION) == 0

    llm.reply = '1. Davalı kira bedelini ödememiştir.'
    assert auth_client.post(url, payload, format='json').status_code == 200
    assert auth_client.post(url, payload, format='json').status_code == 402


# --- rate limits --------------------------------------------------------------

@pytest.fixture
def counting_cache(settings):
    """Tests run with a cache that stores nothing, so limits never apply;
    these ones need a real one."""
    settings.CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
    cache.clear()
    yield
    cache.clear()


def _rates(monkeypatch, **rates):
    from rest_framework.throttling import SimpleRateThrottle
    monkeypatch.setattr(SimpleRateThrottle, 'THROTTLE_RATES', {**SimpleRateThrottle.THROTTLE_RATES, **rates})


def test_login_attempts_from_one_address_are_limited(api_client, user, counting_cache, monkeypatch):
    _rates(monkeypatch, login='3/min')
    attempt = {'email': user.email, 'password': 'yanlis'}

    codes = [api_client.post(f'{AUTH}login/', attempt, format='json').status_code for _ in range(4)]

    assert codes == [401, 401, 401, 429]
    # Not even the right password gets through until the window passes...
    assert api_client.post(f'{AUTH}login/', {'email': user.email, 'password': PASSWORD}, format='json').status_code == 429
    # ...but another address is unaffected.
    elsewhere = api_client.post(
        f'{AUTH}login/', {'email': user.email, 'password': PASSWORD}, format='json', REMOTE_ADDR='10.9.8.7')
    assert elsewhere.status_code == 200


def test_registration_and_password_reset_are_limited_per_address(api_client, counting_cache, monkeypatch):
    _rates(monkeypatch, register='1/hour', password_reset='1/hour')

    def register(n):
        return api_client.post(f'{AUTH}register/', {
            'email': f'kisi{n}@example.com', 'username': f'kisi{n}', 'password': NEW_PASSWORD,
            'accept_terms': True}, format='json')

    assert [register(1).status_code, register(2).status_code] == [201, 429]
    reset = [api_client.post(f'{AUTH}password-reset/', {'email': 'a@example.com'}, format='json').status_code
             for _ in range(2)]
    assert reset == [200, 429]


def test_search_is_limited_per_user_not_per_address(auth_client, other_user, counting_cache, monkeypatch):
    _rates(monkeypatch, search='2/min')
    other = APIClient()
    other.force_authenticate(other_user)

    codes = [auth_client.get('/api/v1/documents/', {'q': 'kira'}).status_code for _ in range(3)]

    assert codes == [200, 200, 429]
    assert other.get('/api/v1/documents/', {'q': 'kira'}).status_code == 200   # same address, different user


def test_model_calls_share_one_limit(auth_client, user, counting_cache, monkeypatch, llm):
    _rates(monkeypatch, ai='1/min')
    assert auth_client.post(f'/api/v1/documents/{DocumentFactory().id}/summary/').status_code == 200
    limited = _ask(auth_client, user)
    assert limited.status_code == 429
    # A limited request is not a used allowance.
    assert _used(user, plans.CHAT) == 0
    # The rest of the drafts API is not limited by it.
    assert auth_client.get('/api/v1/practice/drafts/').status_code == 200


# --- citation reports ---------------------------------------------------------

def test_reporting_an_answer_keeps_a_copy_of_it(auth_client, user):
    session = ChatSessionFactory(owner=user)
    ChatMessage.objects.create(session=session, role='user', content='Kira artışı sınırı nedir?')
    answer = ChatMessage.objects.create(
        session=session, role='assistant', content='Sınır %25 [1.1].',
        citations=[{'index': 1, 'title': 'TBK 344'}], verification={'status': 'ok'},
    )

    response = auth_client.post(
        f'/api/v1/chat/messages/{answer.id}/report/', {'marker': '1.1', 'note': 'Kaynakta böyle yazmıyor.'}, format='json')

    assert response.status_code == 201
    report = CitationReport.objects.get()
    assert (report.reporter, report.message, report.status) == (user, answer, 'open')
    assert (report.marker, report.note) == ('1.1', 'Kaynakta böyle yazmıyor.')
    assert report.question == 'Kira artışı sınırı nedir?' and report.answer == 'Sınır %25 [1.1].'
    assert report.citations == [{'index': 1, 'title': 'TBK 344'}]

    session.delete()
    report.refresh_from_db()
    assert report.message is None and report.answer == 'Sınır %25 [1.1].'


def test_only_ones_own_answers_can_be_reported(auth_client, user, other_user, api_client):
    theirs = ChatMessage.objects.create(session=ChatSessionFactory(owner=other_user), role='assistant', content='x')
    question = ChatMessage.objects.create(session=ChatSessionFactory(owner=user), role='user', content='Soru?')

    assert auth_client.post(f'/api/v1/chat/messages/{theirs.id}/report/', {}, format='json').status_code == 404
    assert auth_client.post(f'/api/v1/chat/messages/{question.id}/report/', {}, format='json').status_code == 404
    assert api_client.post(f'/api/v1/chat/messages/{theirs.id}/report/', {}, format='json').status_code == 401
    assert not CitationReport.objects.exists()


# --- calculators without an account -------------------------------------------

def test_a_visitor_can_use_a_calculator_and_nothing_is_recorded(api_client):
    response = api_client.post(
        '/api/v1/practice/calculators/icra_harci/', {'tutar': 1000, 'rate_percent': 4.55}, format='json')
    assert response.status_code == 200 and response.json()
    assert not FeeCalculation.objects.exists()


def test_a_signed_in_users_calculation_is_still_recorded(auth_client, user):
    auth_client.post('/api/v1/practice/calculators/icra_harci/', {'tutar': 1000, 'rate_percent': 4.55}, format='json')
    assert FeeCalculation.objects.get().owner == user


def test_public_calculators_are_rate_limited(api_client, counting_cache, monkeypatch):
    _rates(monkeypatch, public='2/min')
    codes = [
        api_client.post('/api/v1/practice/calculators/icra_harci/', {'tutar': 1, 'rate_percent': 1}, format='json').status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]


def test_nothing_else_opened_up_to_visitors(api_client):
    for url in ['/api/v1/practice/matters/', '/api/v1/practice/uploads/', '/api/v1/practice/drafts/',
                '/api/v1/documents/?q=kira', '/api/v1/chat/sessions/', f'{AUTH}usage/', f'{AUTH}me/']:
        assert api_client.get(url).status_code == 401, url


# --- operations ---------------------------------------------------------------

def test_readiness_checks_the_database(api_client, monkeypatch):
    assert api_client.get('/api/v1/health/ready/').json() == {'status': 'ok', 'database': True, 'cache': True}

    def broken():
        raise RuntimeError('down')

    monkeypatch.setattr('apps.api.views.connection.cursor', broken)
    response = api_client.get('/api/v1/health/ready/')
    assert response.status_code == 503 and response.json()['database'] is False
    assert api_client.get('/api/v1/health/').status_code == 200   # liveness is a separate question


def _daily_runs_on_time():
    """A finished daily run ten hours ago for every source with a crawler."""
    from datetime import timedelta

    from apps.ingestion.models import CrawlJob
    from apps.jurisdictions.models import Source
    from apps.search.adapters import ADAPTER_REGISTRY

    for source in Source.objects.filter(key__in=ADAPTER_REGISTRY):
        CrawlJob.objects.create(source=source, kind='daily', mode='full', status='done',
                                finished_at=timezone.now() - timedelta(hours=10))


def test_operations_digest_lists_what_needs_attention(user, settings):
    from datetime import timedelta

    from apps.api.tasks import send_operations_digest
    from apps.ingestion.models import CrawlJob
    from apps.uyap.models import UyapBridgeDevice

    from .factories import SourceFactory

    settings.ADMINS = ['ops@example.com']
    settings.EMBEDDINGS_ENABLED = True
    now = timezone.now()
    _daily_runs_on_time()   # see the next test for when they are not

    assert send_operations_digest() == 0 and mail.outbox == []     # nothing wrong: no e-mail

    source = SourceFactory(name='Yargıtay')
    CrawlJob.objects.create(source=source, status=CrawlJob.Status.ERROR, finished_at=now)
    CrawlJob.objects.create(source=source, status=CrawlJob.Status.ERROR, finished_at=now - timedelta(days=3))  # old news
    paused = CrawlJob.objects.create(source=SourceFactory(key='tr-danistay', name='Danıştay'), status=CrawlJob.Status.PAUSED)
    CrawlJob.objects.filter(pk=paused.pk).update(created_at=now - timedelta(days=2))
    UyapBridgeDevice.objects.create(owner=user, name='Ofis', token_hash='h1', last_error='UYAP yanıt vermedi', last_error_at=now)
    UyapBridgeDevice.objects.create(owner=user, name='Eski', token_hash='h2', last_error='x', last_error_at=now, revoked_at=now)
    CitationReport.objects.create(answer='Yanıt.')
    stale = DocumentFactory()
    type(stale).objects.filter(pk=stale.pk).update(fetched_at=now - timedelta(days=2), embedding=None)

    assert send_operations_digest() == 5

    message = mail.outbox[0]
    assert message.to == ['ops@example.com'] and '5 konu' in message.subject
    assert message.body.count('Tarama hata ile bitti: Yargıtay') == 1
    assert 'duraklatılmış: Danıştay' in message.body
    assert '1 cihazda hata verdi: UYAP yanıt vermedi' in message.body
    assert 'hatalı atıf bildirimi: 1' in message.body
    assert 'embedding bekleyen belge: 1' in message.body


def test_production_settings_refuse_to_start_half_configured():
    """Run in a separate process: importing production settings here would
    replace the test settings."""
    import os
    import subprocess
    import sys

    complete = {
        'DJANGO_SETTINGS_MODULE': 'config.settings.production', 'DJANGO_SECRET_KEY': 'x' * 60,
        'DJANGO_ALLOWED_HOSTS': 'example.com', 'CORS_ALLOWED_ORIGINS': 'https://example.com',
        'DATABASE_URL': 'postgres://u:p@db:5432/x', 'CELERY_BROKER_URL': 'redis://redis:6379/0',
        'EMAIL_HOST': 'smtp.example.com', 'FRONTEND_URL': 'https://example.com',
    }
    code = (
        'import django; django.setup(); from django.conf import settings as s; '
        'print(s.DEBUG, s.EMAIL_VERIFICATION_REQUIRED, s.CSRF_TRUSTED_ORIGINS, s.REST_FRAMEWORK["NUM_PROXIES"], '
        's.CACHES["default"]["BACKEND"].rsplit(".", 1)[1], "whitenoise.middleware.WhiteNoiseMiddleware" in s.MIDDLEWARE)'
    )

    def run(env):
        base = {k: v for k, v in os.environ.items() if k not in complete and not k.startswith(('EMAIL_', 'SENTRY_'))}
        return subprocess.run([sys.executable, '-c', code], env={**base, **env}, capture_output=True, text=True, timeout=120)

    started = run(complete)
    assert started.returncode == 0, started.stderr
    assert started.stdout.split() == ['False', 'True', "['https://example.com']", '1', 'RedisCache', 'True']

    # Before launch, mail can go to the log instead; then no mail server is needed.
    to_log = run({**complete, 'EMAIL_HOST': '', 'EMAIL_BACKEND': 'django.core.mail.backends.console.EmailBackend'})
    assert to_log.returncode == 0, to_log.stderr

    for missing in ('DJANGO_SECRET_KEY', 'EMAIL_HOST', 'FRONTEND_URL'):
        # Set to empty, not left out: a developer's .env would otherwise fill it in.
        refused = run({**complete, missing: ''})
        assert refused.returncode != 0 and f'{missing} must be set' in refused.stderr, missing


# --- hardening (Phase 8) --------------------------------------------------------

def _zip(files: dict) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_a_udf_that_would_expand_without_bound_is_refused_before_it_is_read(monkeypatch):
    from apps.uyap import sync

    monkeypatch.setattr(sync, '_MAX_UDF_XML_BYTES', 1000)
    bomb = _zip({'content.xml': '<template><content>' + 'a' * 100_000 + '</content></template>'})
    assert len(bomb) < 1000   # tiny on the wire
    with pytest.raises(sync.UnreadableDocument):
        sync.extract_udf_text(bomb)


@pytest.mark.parametrize('xml', [
    '<!DOCTYPE t [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]><template><content>&b;</content></template>',
    '<?xml version="1.0"?>\n<!doctype t SYSTEM "file:///etc/passwd"><template><content>x</content></template>',
])
def test_a_udf_declaring_entities_is_refused(xml):
    from apps.uyap.sync import UnreadableDocument, extract_udf_text

    with pytest.raises(UnreadableDocument):
        extract_udf_text(_zip({'content.xml': xml}))


def test_an_ordinary_udf_is_still_read():
    from apps.uyap.sync import extract_udf_text

    assert extract_udf_text(_zip({'content.xml': '<template><content>Sayın Mahkeme</content></template>'})) == 'Sayın Mahkeme'


@pytest.mark.parametrize('query', [
    "kira' OR 1=1 --", "a_b:* & !c | (d)", "\\ ' \" ; DROP TABLE", "'x':*", 'مرحبا слово 判決', '%%% ___', "' ' '",
    'kira ' * 300,
])
def test_search_survives_hostile_input(auth_client, query):
    DocumentFactory(title='Kira bedeli', full_text='Kira bedelinin tespiti davası.')
    for params in ({'q': query}, {'q': f'"{query}"'}, {'esas_no': query}, {'q': query, 'sort': 'newest'}):
        response = auth_client.get('/api/v1/documents/', params)
        assert response.status_code == 200, (params, response.content[:200])


def test_admin_sign_in_attempts_are_limited_per_address(client, counting_cache):
    from apps.api import middleware

    url = '/django-admin/login/'
    for _ in range(middleware.ADMIN_LOGIN_ATTEMPTS):
        assert client.post(url, {'username': 'x@example.com', 'password': 'yanlis'}).status_code == 200   # the form again
    blocked = client.post(url, {'username': 'x@example.com', 'password': 'yanlis'})
    assert blocked.status_code == 429 and blocked['Retry-After']
    assert client.get(url).status_code == 200                                              # looking is not attempting
    assert client.post(url, {'username': 'x', 'password': 'y'}, REMOTE_ADDR='10.1.2.3').status_code == 200


def test_a_request_that_cannot_reach_the_database_is_told_to_retry(auth_client, monkeypatch):
    from django.db import OperationalError

    def busy(*args, **kwargs):
        raise OperationalError("couldn't get a connection after 15.00 sec")

    monkeypatch.setattr('apps.accounts.views.plans.usage_summary', busy)
    response = auth_client.get(f'{AUTH}usage/')
    assert response.status_code == 503 and response.json()['code'] == 'busy' and response['Retry-After'] == '5'


def test_operations_digest_warns_when_a_daily_crawl_has_not_finished_for_too_long(settings):
    from datetime import timedelta

    from apps.api.tasks import operations_problems
    from apps.ingestion.models import CrawlJob

    from .factories import SourceFactory

    settings.CRAWL_DAILY_STALE_HOURS = 36
    now = timezone.now()
    _daily_runs_on_time()
    stale, never = (SourceFactory(key=k, name=n) for k, n in [('tr-danistay', 'Danıştay'), ('tr-aym', 'Anayasa Mahkemesi')])
    CrawlJob.objects.filter(source__in=[stale, never]).delete()
    CrawlJob.objects.create(source=stale, kind='daily', mode='date_range', status='done', finished_at=now - timedelta(hours=50))
    # A finished backfill is not a daily run.
    CrawlJob.objects.create(source=never, kind='backfill', mode='full', status='done', finished_at=now)

    lines = [line for line in operations_problems(now - timedelta(days=1)) if 'Günlük güncelleme' in line]

    assert len(lines) == 2
    assert 'Anayasa Mahkemesi (son: hiç)' in lines[0]
    assert 'Danıştay (son: ' in lines[1] and 'hiç' not in lines[1]
