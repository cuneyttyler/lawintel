"""The two staff-only API surfaces: the crawler and the AI provider settings."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.ingestion.models import CrawlJob
from apps.rag.models import AIProviderConfig
from apps.rag.providers import ProviderError

from .factories import SourceFactory

pytestmark = pytest.mark.django_db

JOBS = '/api/v1/ingestion/crawl-jobs/'
AI = '/api/v1/chat/admin/ai-config/'

STAFF_ONLY = [
    ('get', JOBS), ('post', JOBS), ('get', f'{JOBS}default_keywords/'),
    ('get', AI), ('post', AI), ('get', f'{AI}providers/'), ('get', f'{AI}models/'),
]


@pytest.mark.parametrize('method,url', STAFF_ONLY)
def test_admin_endpoints_reject_ordinary_users(auth_client, method, url):
    assert getattr(auth_client, method)(url).status_code == 403


@pytest.mark.parametrize('method,url', STAFF_ONLY)
def test_admin_endpoints_reject_anonymous_requests(api_client, method, url):
    assert getattr(api_client, method)(url).status_code == 401


# --- crawler -----------------------------------------------------------------

@pytest.fixture
def started_jobs(monkeypatch):
    """Stands in for the background crawl so creating a job starts nothing."""
    started = []
    monkeypatch.setattr('apps.ingestion.views.start_crawl_job_async', started.append)
    return started


def test_start_keyword_crawl(staff_client, staff_user, started_jobs):
    source = SourceFactory(key='tr-yargitay')
    response = staff_client.post(JOBS, {
        'source': source.id, 'seed_keywords': ['kira', 'tahliye'], 'max_pages': 3, 'page_size': 10,
    }, format='json')

    assert response.status_code == 201
    job = CrawlJob.objects.get()
    assert (job.mode, job.seed_keywords, job.max_pages, job.page_size) == ('seed_keywords', ['kira', 'tahliye'], 3, 10)
    assert job.requested_by == staff_user
    assert started_jobs == [job.id]
    body = response.json()
    assert (body['status'], body['source_key'], body['requested_by_email']) == ('pending', 'tr-yargitay', staff_user.email)


def test_aym_crawl_is_a_full_archive_run_and_ignores_keywords(staff_client, started_jobs):
    source = SourceFactory(key='tr-aym', name='Anayasa Mahkemesi')
    staff_client.post(JOBS, {'source': source.id, 'seed_keywords': ['kira']}, format='json')
    job = CrawlJob.objects.get()
    assert (job.mode, job.seed_keywords) == ('full', [])


def test_crawl_limits_are_clamped(staff_client, started_jobs):
    source = SourceFactory()
    staff_client.post(JOBS, {'source': source.id, 'max_pages': 100_000, 'page_size': 5_000}, format='json')
    job = CrawlJob.objects.get()
    assert (job.max_pages, job.page_size) == (300, 100)


def test_crawl_requires_a_known_source(staff_client, started_jobs):
    assert staff_client.post(JOBS, {'source': 999_999}, format='json').status_code == 400
    assert staff_client.post(JOBS, {}, format='json').status_code == 400
    assert started_jobs == []


def test_crawl_jobs_are_listed_newest_first_and_cannot_be_edited(staff_client, started_jobs):
    source = SourceFactory()
    first = staff_client.post(JOBS, {'source': source.id}, format='json').json()
    second = staff_client.post(JOBS, {'source': source.id}, format='json').json()
    # Two rows created back to back can share a timestamp on Windows' clock.
    CrawlJob.objects.filter(id=first['id']).update(created_at=timezone.now() - timedelta(minutes=5))

    listed = staff_client.get(JOBS).json()['results']

    assert [job['id'] for job in listed] == [second['id'], first['id']]
    assert staff_client.patch(f'{JOBS}{first["id"]}/', {'status': 'done'}, format='json').status_code == 405
    assert staff_client.delete(f'{JOBS}{first["id"]}/').status_code == 405


def test_default_keywords(staff_client):
    keywords = staff_client.get(f'{JOBS}default_keywords/').json()['keywords']
    assert 'tazminat' in keywords and len(keywords) >= 20


# --- AI provider settings ----------------------------------------------------

def test_no_config_yet(staff_client):
    response = staff_client.get(AI)
    assert response.status_code == 200
    assert response.content in (b'', b'null')


def test_provider_list(staff_client):
    values = [p['value'] for p in staff_client.get(f'{AI}providers/').json()]
    assert values == ['anthropic', 'openai', 'google', 'mistral']


def test_save_config_encrypts_the_key_and_only_returns_a_hint(staff_client, staff_user):
    response = staff_client.post(AI, {
        'provider': 'anthropic', 'model': 'claude-sonnet-5', 'api_key': 'sk-ant-secret-1234',
    }, format='json')

    assert response.status_code == 201
    body = response.json()
    assert 'api_key' not in body
    assert body['key_hint'].endswith('1234') and 'secret' not in body['key_hint']
    assert body['provider_display'] == 'Anthropic'

    config = AIProviderConfig.objects.get()
    assert 'sk-ant-secret-1234' not in config.api_key_encrypted
    assert config.get_api_key() == 'sk-ant-secret-1234'
    assert (config.is_active, config.updated_by) == (True, staff_user)

    assert 'sk-ant-secret-1234' not in staff_client.get(AI).content.decode()


def test_saving_a_second_config_deactivates_the_first(staff_client):
    staff_client.post(AI, {'provider': 'anthropic', 'model': 'a', 'api_key': 'key-one-1111'}, format='json')
    staff_client.post(AI, {'provider': 'openai', 'model': 'b', 'api_key': 'key-two-2222'}, format='json')

    assert AIProviderConfig.objects.filter(is_active=True).count() == 1
    active = staff_client.get(AI).json()
    assert (active['provider'], active['model']) == ('openai', 'b')


@pytest.mark.parametrize('payload', [
    {'model': 'a', 'api_key': 'k'},
    {'provider': 'anthropic', 'api_key': 'k'},
    {'provider': 'anthropic', 'model': 'a'},
    {'provider': 'not-a-provider', 'model': 'a', 'api_key': 'k'},
])
def test_save_config_validation(staff_client, payload):
    assert staff_client.post(AI, payload, format='json').status_code == 400
    assert not AIProviderConfig.objects.exists()


def test_models_endpoint_lists_what_the_provider_returns(staff_client, monkeypatch):
    calls = []

    def fake_list_models(provider, api_key):
        calls.append((provider, api_key))
        return ['model-a', 'model-b']

    monkeypatch.setattr('apps.rag.views.providers.list_models', fake_list_models)
    response = staff_client.get(f'{AI}models/', {'provider': 'openai', 'api_key': 'sk-test'})

    assert response.json() == {'models': ['model-a', 'model-b']}
    assert calls == [('openai', 'sk-test')]
    assert not AIProviderConfig.objects.exists()  # looking up models never stores the key


def test_models_endpoint_requires_provider_and_key(staff_client):
    assert staff_client.get(f'{AI}models/', {'provider': 'openai'}).status_code == 400
    assert staff_client.get(f'{AI}models/', {'api_key': 'k'}).status_code == 400


def test_models_endpoint_surfaces_the_providers_error(staff_client, monkeypatch):
    def rejected(provider, api_key):
        raise ProviderError('invalid x-api-key')

    monkeypatch.setattr('apps.rag.views.providers.list_models', rejected)
    response = staff_client.get(f'{AI}models/', {'provider': 'anthropic', 'api_key': 'bad'})
    assert response.status_code == 400
    assert 'invalid x-api-key' in response.json()['detail']
