"""The two staff-only API surfaces: the crawler and the AI provider settings."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.ingestion.models import CrawlJob
from apps.rag.models import AIProviderConfig
from apps.rag.providers import ProviderError
from apps.search.models import SearchMiss

from .factories import DocumentFactory, SourceFactory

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
    """Stands in for queueing the crawl, so creating a job runs nothing."""
    started = []
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: started.append(job.id))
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
    assert body['progress'] == {'units_done': 0, 'units_total': 2}


def test_start_date_range_crawl(staff_client, started_jobs):
    source = SourceFactory(key='tr-yargitay')
    response = staff_client.post(JOBS, {
        'source': source.id, 'mode': 'date_range', 'date_from': '2024-03-01', 'date_to': '2024-03-10',
        'page_size': 100, 'seed_keywords': ['yok sayılır'],
    }, format='json')

    assert response.status_code == 201
    job = CrawlJob.objects.get()
    assert (job.mode, str(job.date_from), str(job.date_to), job.seed_keywords) == (
        'date_range', '2024-03-01', '2024-03-10', [])
    assert response.json()['progress'] == {'units_done': 0, 'units_total': 2}   # a week per unit


@pytest.mark.parametrize('payload,field', [
    ({'mode': 'date_range'}, 'date_from'),
    ({'mode': 'date_range', 'date_from': '2024-03-01'}, 'date_from'),
    ({'mode': 'date_range', 'date_from': '2024-03-10', 'date_to': '2024-03-01'}, 'date_from'),
    ({'mode': 'date_range', 'date_from': '2024-03-01', 'date_to': '2999-01-01'}, 'date_to'),
    ({'mode': 'full'}, 'mode'),                    # Yargıtay has no full listing
    ({'mode': 'not-a-mode'}, 'mode'),
])
def test_crawl_validation(staff_client, started_jobs, payload, field):
    source = SourceFactory(key='tr-yargitay')
    response = staff_client.post(JOBS, {'source': source.id, **payload}, format='json')
    assert response.status_code == 400
    assert field in response.json()
    assert started_jobs == [] and not CrawlJob.objects.exists()


def test_source_default_mode_is_its_full_listing_where_it_has_one(staff_client, started_jobs):
    aym = SourceFactory(key='tr-aym', name='Anayasa Mahkemesi')
    staff_client.post(JOBS, {'source': aym.id, 'seed_keywords': ['kira']}, format='json')
    job = CrawlJob.objects.get()
    assert (job.mode, job.seed_keywords) == ('full', [])


def test_aym_cannot_be_crawled_by_date_or_keyword(staff_client, started_jobs):
    aym = SourceFactory(key='tr-aym')
    for mode in ('date_range', 'seed_keywords'):
        response = staff_client.post(JOBS, {
            'source': aym.id, 'mode': mode, 'date_from': '2024-01-01', 'date_to': '2024-01-02',
        }, format='json')
        assert response.status_code == 400


def test_only_one_unfinished_crawl_per_source(staff_client, started_jobs):
    yargitay, danistay = SourceFactory(key='tr-yargitay'), SourceFactory(key='tr-danistay')
    assert staff_client.post(JOBS, {'source': yargitay.id}, format='json').status_code == 201

    again = staff_client.post(JOBS, {'source': yargitay.id}, format='json')
    other = staff_client.post(JOBS, {'source': danistay.id}, format='json')

    assert again.status_code == 400 and 'source' in again.json()
    assert other.status_code == 201

    CrawlJob.objects.filter(source=yargitay).update(status='done')
    assert staff_client.post(JOBS, {'source': yargitay.id}, format='json').status_code == 201


def test_crawl_limits_are_clamped(staff_client, started_jobs):
    source = SourceFactory()
    staff_client.post(JOBS, {'source': source.id, 'max_pages': 100_000, 'page_size': 5_000}, format='json')
    job = CrawlJob.objects.get()
    assert (job.max_pages, job.page_size) == (300, 100)


def test_crawl_requires_a_known_source_with_an_adapter(staff_client, started_jobs):
    assert staff_client.post(JOBS, {'source': 999_999}, format='json').status_code == 400
    assert staff_client.post(JOBS, {}, format='json').status_code == 400
    no_adapter = SourceFactory(key='tr-sayistay', name='Sayıştay')
    assert staff_client.post(JOBS, {'source': no_adapter.id}, format='json').status_code == 400
    assert started_jobs == []


def test_crawl_jobs_are_listed_newest_first_and_cannot_be_edited(staff_client, started_jobs):
    first = staff_client.post(JOBS, {'source': SourceFactory(key='tr-yargitay').id}, format='json').json()
    second = staff_client.post(JOBS, {'source': SourceFactory(key='tr-danistay').id}, format='json').json()
    # Two rows created back to back can share a timestamp on Windows' clock.
    CrawlJob.objects.filter(id=first['id']).update(created_at=timezone.now() - timedelta(minutes=5))

    listed = staff_client.get(JOBS).json()['results']

    assert [job['id'] for job in listed] == [second['id'], first['id']]
    assert staff_client.patch(f'{JOBS}{first["id"]}/', {'status': 'done'}, format='json').status_code == 405
    assert staff_client.delete(f'{JOBS}{first["id"]}/').status_code == 405


def test_pause_resume_and_cancel_a_crawl(staff_client, started_jobs):
    job = CrawlJob.objects.create(source=SourceFactory(key='tr-yargitay'), mode='seed_keywords', status='running')
    url = f'{JOBS}{job.id}/'

    assert staff_client.post(f'{url}pause/').json()['status'] == 'paused'
    assert staff_client.post(f'{url}pause/').status_code == 409          # already paused

    resumed = staff_client.post(f'{url}resume/')
    assert resumed.json()['status'] == 'running'
    assert started_jobs == [job.id]                                      # the chain was queued again
    assert staff_client.post(f'{url}resume/').status_code == 409         # not paused any more

    assert staff_client.post(f'{url}cancel/').json()['status'] == 'cancelled'
    assert staff_client.post(f'{url}cancel/').status_code == 409         # already over
    assert staff_client.post(f'{url}resume/').status_code == 409


@pytest.mark.parametrize('action', ['pause', 'resume', 'cancel'])
def test_crawl_controls_are_staff_only(auth_client, action):
    job = CrawlJob.objects.create(source=SourceFactory(), mode='seed_keywords', status='running')
    assert auth_client.post(f'{JOBS}{job.id}/{action}/').status_code == 403
    job.refresh_from_db()
    assert job.status == 'running'


def test_default_keywords(staff_client):
    keywords = staff_client.get(f'{JOBS}default_keywords/').json()['keywords']
    assert 'tazminat' in keywords and len(keywords) >= 20


def test_missed_searches_feed_the_next_keyword_crawl(staff_client, started_jobs):
    SearchMiss.objects.create(normalized_query='ecrimisil davasi', query='Ecrimisil Davası', count=7)
    SearchMiss.objects.create(normalized_query='muris muvazaasi', query='muris muvazaası', count=3)
    url = f'{JOBS}missed_searches/'

    listed = staff_client.get(url).json()['searches']
    assert [(m['query'], m['count']) for m in listed] == [('Ecrimisil Davası', 7), ('muris muvazaası', 3)]

    staff_client.post(JOBS, {
        'source': SourceFactory(key='tr-yargitay').id, 'mode': 'seed_keywords', 'seed_keywords': ['Ecrimisil  davası'],
    }, format='json')

    assert [m['query'] for m in staff_client.get(url).json()['searches']] == ['muris muvazaası']
    assert SearchMiss.objects.get(normalized_query='ecrimisil davasi').crawled_at is not None


def test_missed_searches_are_staff_only(auth_client):
    assert auth_client.get(f'{JOBS}missed_searches/').status_code == 403


# --- coverage ----------------------------------------------------------------

COVERAGE = '/api/v1/ingestion/coverage/'


def test_coverage_is_staff_only(auth_client, api_client):
    assert auth_client.get(COVERAGE).status_code == 403
    assert api_client.get(COVERAGE).status_code == 401


def test_coverage_reports_each_sources_holdings(staff_client):
    yargitay = SourceFactory(key='tr-yargitay')
    DocumentFactory(source=yargitay, decision_date=date(2019, 5, 1), court_chamber='3. Hukuk Dairesi')
    DocumentFactory(source=yargitay, decision_date=date(2025, 2, 1), court_chamber='9. Hukuk Dairesi',
                    embedding=[0.1] * 1024)
    DocumentFactory(source=yargitay, decision_date=date(2022, 1, 1), court_chamber='9. Hukuk Dairesi')
    done = CrawlJob.objects.create(source=yargitay, mode='seed_keywords', status='done', finished_at=timezone.now())
    CrawlJob.objects.create(source=yargitay, mode='seed_keywords', status='error')
    running = CrawlJob.objects.create(source=yargitay, mode='seed_keywords', status='running')

    body = staff_client.get(COVERAGE).json()
    row = next(s for s in body['sources'] if s['key'] == 'tr-yargitay')
    empty = next(s for s in body['sources'] if s['key'] == 'tr-aym')

    assert (row['documents'], row['without_embedding'], row['chambers']) == (3, 2, 2)
    assert (row['earliest_decision'], row['latest_decision']) == ('2019-05-01', '2025-02-01')
    assert row['crawl_modes'] == ['date_range', 'seed_keywords']
    assert row['active_job'] == str(running.id)
    assert row['failed_jobs'] == 1
    assert row['last_completed_crawl'].startswith(done.finished_at.date().isoformat())
    assert (empty['documents'], empty['active_job'], empty['earliest_decision']) == (0, None, None)
    assert (body['total_documents'], body['total_without_embedding']) == (3, 2)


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


def test_a_backfill_can_start_while_the_daily_job_runs_but_not_beside_another_backfill(staff_client, monkeypatch):
    from apps.ingestion.models import CrawlJob

    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    source = SourceFactory(key='tr-aym', name='Anayasa Mahkemesi')
    CrawlJob.objects.create(source=source, kind='daily', mode='full', status='running')

    first = staff_client.post(JOBS, {'source': source.id}, format='json')
    assert first.status_code == 201 and first.json()['kind'] == 'backfill'

    second = staff_client.post(JOBS, {'source': source.id}, format='json')
    assert second.status_code == 400 and 'arşiv taraması' in second.json()['source'][0]

    coverage = next(s for s in staff_client.get(COVERAGE).json()['sources'] if s['key'] == 'tr-aym')
    assert coverage['active_job'] == first.json()['id'] and coverage['daily_job']


def test_the_daily_update_can_be_run_now_but_not_twice_at_once(staff_client, auth_client, monkeypatch):
    from apps.ingestion.models import CrawlJob

    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    source = SourceFactory(key='tr-danistay', name='Danıştay')
    CrawlJob.objects.create(source=source, kind='backfill', mode='date_range', status='running')   # does not matter

    first = staff_client.post(f'{JOBS}run_daily/', {'source': source.id}, format='json')
    assert first.status_code == 201
    assert (first.json()['kind'], first.json()['mode']) == ('daily', 'date_range')
    assert first.json()['requested_by_email']   # started by hand: the history says by whom
    assert staff_client.post(f'{JOBS}run_daily/', {'source': source.id}, format='json').status_code == 409
    assert auth_client.post(f'{JOBS}run_daily/', {'source': source.id}, format='json').status_code == 403

    body = staff_client.get(COVERAGE).json()
    assert body['daily']['lookback_days'] == 14 and body['daily']['times'] == ['03:00', '15:00']
    danistay = next(s for s in body['sources'] if s['key'] == 'tr-danistay')
    assert danistay['daily_by_date'] is True and danistay['latest_daily']['status'] == 'pending'
    aym = next(s for s in body['sources'] if s['key'] == 'tr-aym')
    assert aym['daily_by_date'] is False and aym['latest_daily'] is None


def test_crawl_steps_go_to_their_own_queue():
    from django.conf import settings

    assert settings.CELERY_TASK_ROUTES['apps.ingestion.tasks.crawl_step'] == {'queue': 'crawl'}
