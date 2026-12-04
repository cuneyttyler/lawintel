"""The crawl engine, driven through a scripted stand-in for a source adapter.
Tasks run inline in tests, so starting a job runs the whole chain of steps
to its end before `start_job` returns."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.documents.models import Document
from apps.ingestion import crawler
from apps.ingestion.models import CrawlJob
from apps.ingestion.tasks import start_incremental_crawls
from apps.search.adapters import (
    ADAPTER_REGISTRY,
    CrawlUnit,
    ListPage,
    LiveResult,
    RateLimited,
    RawDocument,
    SourceUnavailable,
)
from apps.search.tasks import embed_pending_documents

from .factories import DocumentFactory, SourceFactory

pytestmark = pytest.mark.django_db

FAKE_KEY = 'test-fake'


def decision_text(marker: str) -> str:
    """Enough of a decision to pass the crawler's checks (extraction.rejection_reason)."""
    return (f'T.C.\nİSTANBUL 1. ASLİYE TİCARET MAHKEMESİ\nESAS NO : 2024/1\nKARAR NO : 2024/2\n'
            f'DAVA : Alacak\nKARAR TARİHİ : 01/03/2024\n\nMetin {marker}. '
            + 'Davacı vekili dava dilekçesinde özetle alacağın tahsilini istemiştir. ' * 6
            + '\nHÜKÜM: Davanın REDDİNE, istinaf yolu açık olmak üzere karar verildi.')


class FakeAdapter:
    """Lists whatever `pages` says, keyed by (unit kind, unit value, page)."""

    source_key = FAKE_KEY
    crawl_unit_kinds = ('keyword', 'day', 'all')
    pages: dict = {}
    unfetchable: set = set()
    listing_errors: list = []   # exceptions to raise, one per list_page call, before serving pages
    listed: list = []
    fetched: list = []

    def list_page(self, unit, page, page_size):
        type(self).listed.append((unit.kind, unit.value, page))
        if type(self).listing_errors:
            raise type(self).listing_errors.pop(0)
        ids, has_more = type(self).pages.get((unit.kind, unit.value, page), ([], False))
        return ListPage([LiveResult(external_id=i, url=f'https://example.test/{i}', title=f'Karar {i}', snippet='',
                                    metadata={'court_chamber': '1. Daire'}) for i in ids], has_more)

    def fetch_document(self, external_id, **kwargs):
        type(self).fetched.append(external_id)
        if external_id in type(self).unfetchable:
            return None
        return RawDocument(
            external_id=external_id, url='', title='', full_text=decision_text(f'{external_id} yeni'), doc_type='decision',
            court_chamber=kwargs['metadata']['court_chamber'], finality='KESİNLEŞTİ',
        )


@pytest.fixture
def fake(monkeypatch):
    FakeAdapter.pages, FakeAdapter.unfetchable = {}, set()
    FakeAdapter.listing_errors, FakeAdapter.listed, FakeAdapter.fetched = [], [], []
    monkeypatch.setitem(ADAPTER_REGISTRY, FAKE_KEY, FakeAdapter)
    monkeypatch.setattr('apps.ingestion.crawler.time.sleep', lambda seconds: None)
    return FakeAdapter


@pytest.fixture
def source():
    return SourceFactory(key=FAKE_KEY, name='Sahte Kaynak')


def _job(source, **kwargs):
    kwargs.setdefault('mode', CrawlJob.Mode.FULL)
    kwargs.setdefault('page_size', 2)
    return CrawlJob.objects.create(source=source, **kwargs)


def _run(job):
    crawler.start_job(job)
    job.refresh_from_db()
    return job


# --- a whole crawl -----------------------------------------------------------

def test_full_crawl_stores_every_document_and_finishes(fake, source):
    fake.pages = {('all', '', 0): (['a', 'b'], True), ('all', '', 1): (['c'], False)}

    job = _run(_job(source))

    assert job.status == 'done'
    assert (job.documents_created, job.documents_skipped, job.documents_failed) == (3, 0, 0)
    assert job.started_at and job.finished_at and job.current_status_note == ''
    assert fake.listed == [('all', '', 0), ('all', '', 1)]

    doc = Document.objects.get(source=source, external_id='a')
    assert (doc.title, doc.court_chamber, doc.finality) == ('Karar a', '1. Daire', 'KESİNLEŞTİ')
    assert doc.normalized_text and doc.content_hash  # searchable straight away
    assert doc.embedding is None                     # left for the embedding task

    source.refresh_from_db()
    assert source.last_synced_at is not None


def test_documents_already_stored_are_skipped_without_a_fetch(fake, source):
    DocumentFactory(source=source, external_id='a', full_text='eski metin')
    fake.pages = {('all', '', 0): (['a', 'b'], False)}

    job = _run(_job(source))

    assert fake.fetched == ['b']
    assert (job.documents_created, job.documents_skipped) == (1, 1)
    assert Document.objects.get(external_id='a').full_text == 'eski metin'


def test_refresh_existing_refetches_and_updates(fake, source):
    DocumentFactory(source=source, external_id='a', full_text='eski metin')
    fake.pages = {('all', '', 0): (['a'], False)}

    job = _run(_job(source, refresh_existing=True))

    assert (job.documents_created, job.documents_updated) == (0, 1)
    doc = Document.objects.get(external_id='a')
    assert 'Metin a yeni.' in doc.full_text
    assert 'metin a yeni' in doc.normalized_text


def test_a_document_that_cannot_be_fetched_is_counted_and_passed_over(fake, source):
    fake.pages = {('all', '', 0): (['a', 'bad', 'c'], False)}
    fake.unfetchable = {'bad'}

    job = _run(_job(source, page_size=3))

    assert job.status == 'done'
    assert (job.documents_created, job.documents_failed) == (2, 1)


def test_listing_rows_that_carry_their_document_need_no_fetch(fake, source, monkeypatch):
    def list_page(self, unit, page, page_size):
        raw = RawDocument(external_id='x', url='', title='Hazır', full_text=decision_text('hazır'), doc_type='decision')
        return ListPage([LiveResult(external_id='x', url='', title='Hazır', snippet='', document=raw)], False)

    monkeypatch.setattr(FakeAdapter, 'list_page', list_page)
    job = _run(_job(source))
    assert job.documents_created == 1 and fake.fetched == []


# --- units -------------------------------------------------------------------

def test_keyword_crawl_walks_each_keyword_up_to_max_pages(fake, source):
    fake.pages = {
        ('keyword', 'kira', 0): (['k1', 'k2'], True), ('keyword', 'kira', 1): (['k3', 'k4'], True),
        ('keyword', 'kira', 2): (['k5'], False),
        ('keyword', 'miras', 0): (['m1'], False),
    }
    job = _run(_job(source, mode='seed_keywords', seed_keywords=['kira', 'miras'], max_pages=2))

    assert fake.listed == [('keyword', 'kira', 0), ('keyword', 'kira', 1), ('keyword', 'miras', 0)]
    assert (job.documents_created, job.queries_processed) == (5, 2)


def test_keyword_crawl_without_keywords_uses_the_default_list(fake, source):
    job = _run(_job(source, mode='seed_keywords'))
    assert [value for _, value, _ in fake.listed] == crawler.DEFAULT_SEED_KEYWORDS
    assert job.queries_processed == len(crawler.DEFAULT_SEED_KEYWORDS)


def test_date_range_crawl_takes_a_week_at_a_time_newest_first(fake, source):
    fake.pages = {
        ('day', '2024-03-04..2024-03-10', 0): (['w2a', 'w2b'], True),
        ('day', '2024-03-04..2024-03-10', 1): (['w2c'], False),
        ('day', '2024-03-01..2024-03-03', 0): (['w1'], False),   # the start of the range: a short week
    }
    job = _run(_job(source, mode='date_range', date_from=date(2024, 3, 1), date_to=date(2024, 3, 10)))

    assert fake.listed == [('day', '2024-03-04..2024-03-10', 0), ('day', '2024-03-04..2024-03-10', 1),
                           ('day', '2024-03-01..2024-03-03', 0)]
    assert (job.status, job.documents_created, job.queries_processed) == ('done', 4, 2)


def test_a_one_day_range_is_one_day():
    units = crawler.units_for(CrawlJob(mode='date_range', date_from=date(2024, 3, 5), date_to=date(2024, 3, 5)), FakeAdapter())
    assert units == [CrawlUnit('day', '2024-03-05')]


def test_the_pace_speeds_up_again_after_a_quiet_spell(counting_cache, settings):
    from django.core.cache import cache

    settings.CRAWL_PACE_SECONDS = {'adalet-karararama': 5}
    emsal = SourceFactory(key='tr-emsal')
    crawler.slow_down(emsal)
    crawler.slow_down(emsal)
    assert crawler.pace_interval(emsal) == 20

    assert crawler.speed_up(emsal) == 4                     # too soon after the 429: no change
    cache.delete('crawl-hold:adalet-karararama')            # ...QUIET_MINUTES later
    assert crawler.speed_up(emsal) == 2 and crawler.pace_interval(emsal) == 10
    assert crawler.speed_up(emsal) == 2                     # and it waits as long again before the next step
    cache.delete('crawl-hold:adalet-karararama')
    crawler.speed_up(emsal)
    cache.delete('crawl-hold:adalet-karararama')
    assert crawler.speed_up(emsal) == 1 and crawler.pace_interval(emsal) == 5   # never below the base


def test_stop_at_known_ends_a_unit_at_the_first_page_with_nothing_new(fake, source):
    DocumentFactory(source=source, external_id='old1')
    DocumentFactory(source=source, external_id='old2')
    fake.pages = {
        ('all', '', 0): (['new1', 'old1'], True),
        ('all', '', 1): (['old1', 'old2'], True),
        ('all', '', 2): (['never-reached'], False),
    }
    job = _run(_job(source, stop_at_known=True))

    assert fake.listed == [('all', '', 0), ('all', '', 1)]
    assert (job.status, job.documents_created) == ('done', 1)


def test_a_mode_the_source_cannot_do_fails_the_job(fake, source, monkeypatch):
    monkeypatch.setattr(FakeAdapter, 'crawl_unit_kinds', ('keyword',))
    job = _run(_job(source, mode='date_range', date_from=date(2024, 1, 1), date_to=date(2024, 1, 2)))
    assert job.status == 'error'
    assert 'date_range' in job.error_log


def test_a_source_without_an_adapter_fails_the_job():
    job = _run(_job(SourceFactory(key='no-adapter-for-this')))
    assert job.status == 'error'


@pytest.mark.parametrize('adapter_key,expected', [
    ('tr-yargitay', ['date_range', 'seed_keywords']),
    ('tr-danistay', ['date_range', 'seed_keywords']),
    ('tr-emsal', ['date_range', 'seed_keywords']),
    ('tr-mevzuat', ['full', 'seed_keywords']),
    ('tr-aym', ['full']),
])
def test_supported_modes_per_real_source(adapter_key, expected):
    assert crawler.supported_modes(ADAPTER_REGISTRY[adapter_key]) == expected


def test_mevzuat_full_crawl_is_one_unit_per_legislation_type():
    adapter_cls = ADAPTER_REGISTRY['tr-mevzuat']
    job = CrawlJob(source=SourceFactory(key='tr-mevzuat'), mode='full')
    units = crawler.units_for(job, adapter_cls())
    assert units[0] == CrawlUnit('norm_type', '1')
    assert len(units) == len(adapter_cls.NORM_TYPE_CODES)


# --- one step at a time ------------------------------------------------------

def _prepared(job, token='tok'):
    job.cursor = {'token': token, 'unit': 0, 'page': 0}
    job.save()
    return token


def test_each_step_handles_one_page_and_records_where_it_stopped(fake, source):
    fake.pages = {('all', '', 0): (['a', 'b'], True), ('all', '', 1): (['c'], False)}
    job = _job(source)
    token = _prepared(job)

    delay = crawler.run_step(job.id, token)
    job.refresh_from_db()
    assert delay == crawler.DEFAULT_STEP_DELAY_SECONDS
    assert (job.status, job.cursor['unit'], job.cursor['page'], job.documents_created) == ('running', 0, 1, 2)
    assert 'sayfa 1' in job.current_status_note

    assert crawler.run_step(job.id, token) is None
    job.refresh_from_db()
    assert (job.status, job.documents_created) == ('done', 3)


def test_step_delay_can_be_set_per_source(fake, source):
    source.config = {'crawl_delay_seconds': 5}
    source.save()
    fake.pages = {('all', '', 0): (['a'], True)}
    job = _job(source)
    assert crawler.run_step(job.id, _prepared(job)) == 5.0


def test_a_step_from_a_superseded_chain_does_nothing(fake, source):
    fake.pages = {('all', '', 0): (['a'], False)}
    job = _job(source)
    _prepared(job, token='current')
    assert crawler.run_step(job.id, 'stale') is None
    assert fake.listed == [] and not Document.objects.filter(source=source).exists()


@pytest.mark.parametrize('status', ['paused', 'cancelled', 'done', 'error'])
def test_a_step_does_nothing_unless_the_job_is_running(fake, source, status):
    job = _job(source, status=status)
    assert crawler.run_step(job.id, _prepared(job)) is None
    assert fake.listed == []


def test_a_cancel_arriving_mid_page_is_not_overwritten(fake, source, monkeypatch):
    job = _job(source)
    token = _prepared(job)

    def list_page(self, unit, page, page_size):
        crawler.cancel_job(job)   # the operator clicks cancel while the page is being read
        return ListPage([], True)

    monkeypatch.setattr(FakeAdapter, 'list_page', list_page)
    assert crawler.run_step(job.id, token) is None
    job.refresh_from_db()
    assert job.status == 'cancelled'


# --- failures, pause and resume ----------------------------------------------

def test_a_listing_failure_is_retried_with_growing_backoff(fake, source):
    job = _job(source)
    token = _prepared(job)
    fake.listing_errors = [SourceUnavailable('timeout'), SourceUnavailable('timeout')]

    first = crawler.run_step(job.id, token)
    second = crawler.run_step(job.id, token)
    job.refresh_from_db()

    assert (first, second) == (60.0, 120.0)
    assert (job.status, job.consecutive_failures) == ('running', 2)
    assert 'timeout' in job.error_log
    assert job.cursor['page'] == 0  # nothing was skipped: the same page is tried again


def test_a_success_clears_the_failure_count(fake, source):
    fake.pages = {('all', '', 0): (['a'], True)}
    job = _job(source)
    token = _prepared(job)
    fake.listing_errors = [SourceUnavailable('timeout')]
    crawler.run_step(job.id, token)
    crawler.run_step(job.id, token)
    job.refresh_from_db()
    assert (job.consecutive_failures, job.documents_created) == (0, 1)


def test_repeated_failures_pause_the_job_instead_of_hammering_the_site(fake, source):
    fake.listing_errors = [SourceUnavailable('HTTP 503')] * 20
    job = _run(_job(source))

    assert job.status == 'paused'
    assert job.consecutive_failures == crawler.MAX_CONSECUTIVE_FAILURES
    assert len(fake.listed) == crawler.MAX_CONSECUTIVE_FAILURES
    assert 'yanıt vermedi' in job.current_status_note


def test_resume_carries_on_from_the_page_it_stopped_at(fake, source):
    fake.pages = {('all', '', 0): (['a', 'b'], True), ('all', '', 1): (['c'], False)}
    job = _job(source)
    token = _prepared(job)
    crawler.run_step(job.id, token)            # page 0 done
    assert crawler.pause_job(job) is True
    assert crawler.run_step(job.id, token) is None

    fake.listed.clear()
    assert crawler.resume_job(job) is True
    job.refresh_from_db()

    assert fake.listed == [('all', '', 1)]
    assert (job.status, job.documents_created) == ('done', 3)
    assert job.cursor['token'] != token        # the old chain is retired


def test_pause_resume_and_cancel_only_apply_in_the_right_states(fake, source):
    done = _job(source, status='done')
    assert (crawler.pause_job(done), crawler.resume_job(done), crawler.cancel_job(done)) == (False, False, False)

    paused = _job(source, status='paused')
    assert crawler.pause_job(paused) is False
    assert crawler.cancel_job(paused) is True
    paused.refresh_from_db()
    assert paused.status == 'cancelled' and paused.finished_at


# --- the daily run -----------------------------------------------------------

def test_incremental_run_starts_a_daily_job_per_source(settings, monkeypatch):
    settings.CRAWL_INCREMENTAL_LOOKBACK_DAYS = 14
    settings.CRAWL_DAILY_KNOWN_PAGES = 3
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)

    started = start_incremental_crawls()

    assert sorted(started) == ['tr-aym', 'tr-danistay', 'tr-emsal', 'tr-mevzuat', 'tr-yargitay']
    assert set(CrawlJob.objects.values_list('kind', flat=True)) == {'daily'}
    today = timezone.localdate()
    yargitay = CrawlJob.objects.get(source__key='tr-yargitay')
    assert (yargitay.mode, yargitay.date_from, yargitay.date_to) == ('date_range', today - timedelta(days=14), today)
    aym = CrawlJob.objects.get(source__key='tr-aym')
    assert (aym.mode, aym.known_pages_to_stop) == ('full', 3)   # stops once it has caught up


def test_the_weekly_thorough_run_reads_listings_to_the_end(monkeypatch):
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    start_incremental_crawls(thorough=True)
    assert CrawlJob.objects.get(source__key='tr-mevzuat').known_pages_to_stop == 0


def test_a_running_backfill_does_not_hold_up_the_daily_job(monkeypatch):
    """The point of having two kinds: a backfill can take weeks."""
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    yargitay = SourceFactory(key='tr-yargitay')
    CrawlJob.objects.create(source=yargitay, kind='backfill', mode='date_range', status='running')

    assert 'tr-yargitay' in start_incremental_crawls()
    assert CrawlJob.objects.filter(source=yargitay, kind='daily').count() == 1


def test_an_unfinished_daily_job_is_not_doubled(monkeypatch):
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    danistay = SourceFactory(key='tr-danistay')
    CrawlJob.objects.create(source=danistay, kind='daily', mode='date_range', status='paused')

    assert 'tr-danistay' not in start_incremental_crawls()
    assert CrawlJob.objects.filter(source=danistay, kind='daily').count() == 1


def test_known_pages_to_stop_waits_for_a_run_of_pages_with_nothing_new(fake, source):
    for i in 'abcdefgh':
        DocumentFactory(source=source, external_id=i)
    fake.pages = {
        ('all', '', 0): (['a', 'b'], True),      # known
        ('all', '', 1): (['new1', 'c'], True),   # something new: the count starts again
        ('all', '', 2): (['d', 'e'], True),      # known
        ('all', '', 3): (['f', 'g'], True),      # known
        ('all', '', 4): (['h'], True),           # known: third in a row, stop
        ('all', '', 5): (['new2'], False),       # never reached
    }

    job = _run(_job(source, known_pages_to_stop=3))

    assert job.status == 'done'
    assert [page for _, _, page in fake.listed] == [0, 1, 2, 3, 4]
    assert job.documents_created == 1


# --- one pace per site -----------------------------------------------------------

@pytest.fixture
def counting_cache(settings):
    from django.core.cache import cache

    settings.CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
    cache.clear()
    yield cache
    cache.clear()


def test_requests_to_one_pace_group_wait_for_each_other_whoever_makes_them(counting_cache, monkeypatch):
    slept = []
    monkeypatch.setattr('apps.ingestion.crawler.time.sleep', lambda seconds: slept.append(seconds))
    yargitay, danistay, aym = (SourceFactory(key=k) for k in ('tr-yargitay', 'tr-danistay', 'tr-aym'))

    crawler._pace(yargitay)
    assert slept == []                 # the first request goes at once
    crawler._pace(aym)
    assert slept == []                 # a site elsewhere is not held up
    crawler._pace(danistay)            # Danıştay shares Yargıtay's infrastructure: it waits its turn
    assert slept and all(s == 0.25 for s in slept)


def test_pace_intervals_come_from_the_group_and_a_429_doubles_them(counting_cache, settings):
    settings.CRAWL_PACE_SECONDS = {'adalet-karararama': 3, 'tr-aym': 1}
    yargitay, emsal, aym = (SourceFactory(key=k) for k in ('tr-yargitay', 'tr-emsal', 'tr-aym'))
    assert (crawler.pace_interval(yargitay), crawler.pace_interval(aym)) == (3, 1)

    assert crawler.slow_down(yargitay) == 2
    assert crawler.pace_interval(emsal) == 6            # the whole group slows down
    assert crawler.pace_interval(aym) == 1              # nobody else does
    for _ in range(5):
        crawler.slow_down(emsal)
    assert crawler.pace_interval(yargitay) == 3 * crawler.MAX_SLOWDOWN


def test_a_429_on_the_listing_waits_minutes_and_slows_the_group(fake, source, counting_cache):
    fake.listing_errors = [RateLimited('429 Too Many Requests')]
    fake.pages = {('all', '', 0): (['a'], False)}
    job = _job(source)

    delay = crawler.run_step(job.id, _prepared(job))

    job.refresh_from_db()
    assert delay == crawler.RATE_LIMIT_BACKOFF_SECONDS
    assert (job.status, job.consecutive_failures, job.cursor['page']) == ('running', 1, 0)
    assert '429' in job.current_status_note and 'dk sonra' in job.current_status_note
    assert crawler.pace_interval(source) == 2           # was 1


def test_a_429_honours_retry_after_when_it_is_longer(fake, source, counting_cache):
    fake.listing_errors = [RateLimited('429', retry_after=1800)]
    job = _job(source)
    assert crawler.run_step(job.id, _prepared(job)) == 1800


def test_a_site_failing_mid_page_is_retried_not_written_off(fake, source, monkeypatch):
    """Before: a document whose fetch failed was counted as unreadable and
    the crawl moved on, so a backfill never came back for it."""
    fake.pages = {('all', '', 0): (['a', 'b', 'c'], False)}
    original = FakeAdapter.fetch_document

    def flaky(self, external_id, **kwargs):
        if external_id == 'b' and not getattr(flaky, 'recovered', False):
            raise RateLimited('429')
        return original(self, external_id, **kwargs)

    monkeypatch.setattr(FakeAdapter, 'fetch_document', flaky)
    job = _job(source)
    token = _prepared(job)

    assert crawler.run_step(job.id, token) == crawler.RATE_LIMIT_BACKOFF_SECONDS
    job.refresh_from_db()
    assert (job.cursor['unit'], job.cursor['page']) == (0, 0)         # same page next time
    assert (job.documents_created, job.documents_failed) == (1, 0)    # 'a' kept; 'b' not written off
    assert list(Document.objects.filter(source=source).values_list('external_id', flat=True)) == ['a']

    flaky.recovered = True
    assert crawler.run_step(job.id, token) is None                    # the page again, to the end
    job.refresh_from_db()
    assert job.status == 'done'
    assert (job.documents_created, job.documents_skipped, job.documents_failed) == (3, 1, 0)


def test_both_kinds_of_job_go_through_the_pace(fake, source, monkeypatch):
    paced = []
    monkeypatch.setattr('apps.ingestion.crawler._pace', lambda src: paced.append(src.key))
    fake.pages = {('all', '', 0): (['a', 'b'], False)}
    _run(_job(source, kind='daily'))
    assert paced == [source.key] * 3   # one listing page and two documents


# --- embeddings --------------------------------------------------------------

def test_embedding_task_fills_in_missing_embeddings(settings, monkeypatch):
    settings.EMBEDDINGS_ENABLED = True
    seen = []

    def fake_embed(texts):
        seen.extend(texts)
        return [[0.5] * 1024 for _ in texts]

    monkeypatch.setattr('apps.search.embeddings.embed_passages', fake_embed)
    had_one = DocumentFactory(embedding=[0.1] * 1024)
    for _ in range(5):
        DocumentFactory()

    assert embed_pending_documents(batch_size=2, max_batches=10) == 5
    assert len(seen) == 5
    assert not Document.objects.filter(embedding__isnull=True).exists()
    had_one.refresh_from_db()
    assert had_one.embedding[0] == pytest.approx(0.1)  # untouched
    assert len(Document.objects.exclude(id=had_one.id).first().embedding) == 1024


def test_embedding_task_does_nothing_when_embeddings_are_switched_off(settings, monkeypatch):
    settings.EMBEDDINGS_ENABLED = False
    monkeypatch.setattr('apps.search.embeddings.embed_passages', lambda texts: pytest.fail('must not be called'))
    DocumentFactory()
    assert embed_pending_documents() == 0


def test_resuming_or_cancelling_clears_the_error_messages(fake, source, monkeypatch):
    monkeypatch.setattr('apps.ingestion.crawler.start_job', lambda job: None)
    paused = _job(source, status='paused', error_log='[08:11] 429 Too Many Requests', consecutive_failures=5)
    assert crawler.resume_job(paused)
    paused.refresh_from_db()
    assert (paused.status, paused.error_log, paused.consecutive_failures) == ('running', '', 0)

    assert crawler.cancel_job(paused)
    paused.refresh_from_db()
    assert (paused.status, paused.error_log) == ('cancelled', '')


def test_a_full_list_crawl_can_skip_decisions_older_than_a_date(fake, source):
    """AYM's listing is not in date order, so it is read to the end and only
    the fetches of older decisions are saved."""
    original = FakeAdapter.list_page

    def dated(self, unit, page, page_size):
        listing = original(self, unit, page, page_size)
        for stub in listing.stubs:
            stub.metadata['decision_date'] = date(2019, 6, 1) if stub.external_id.startswith('old') else date(2021, 1, 1)
        return listing

    FakeAdapter.list_page = dated
    try:
        fake.pages = {('all', '', 0): (['new1', 'old1'], True), ('all', '', 1): (['old2', 'new2'], False)}
        job = _run(_job(source, date_from=date(2020, 1, 1)))
    finally:
        FakeAdapter.list_page = original

    assert fake.fetched == ['new1', 'new2']
    assert (job.status, job.documents_created, job.documents_skipped) == ('done', 2, 2)
