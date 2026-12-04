"""Search behaviour (product-v2.md §3): local first, the live sites only as
a fallback, and how results are matched and ordered."""

import json
import math
from datetime import date

import pytest

from apps.search import retrieval
from apps.search.models import SearchMiss
from apps.search.text import query_terms

from apps.documents.models import Document

from .factories import DocumentFactory, SourceFactory

pytestmark = pytest.mark.django_db

DOCS = '/api/v1/documents/'
STREAM = f'{DOCS}search-stream/'


def _titles(response):
    return [row['title'] for row in response.json()['results']]


def _events(response):
    body = b''.join(response.streaming_content).decode('utf-8')
    return [json.loads(frame[len('data: '):]) for frame in body.strip().split('\n\n')]


def _stages(events):
    return [e['stage'] for e in events if e['type'] == 'progress']


def unit(axis: int, lean: float = 0.0, toward: int = 1) -> list[float]:
    """A unit vector along `axis`, optionally tilted toward another axis:
    cosine distance to the pure axis is 1 - sqrt(1 - lean²)."""
    v = [0.0] * 1024
    v[axis] = math.sqrt(1 - lean ** 2)
    v[toward if toward != axis else axis + 1] = lean
    return v


@pytest.fixture
def live(monkeypatch):
    """Records live-search calls and returns whatever `live.found` holds,
    or what `live.fetch()` creates when the call is made (a document the
    sites had and we did not)."""
    class Live:
        calls: list = []
        found: list = []
        fetch = None

    def fake(query, **kwargs):
        Live.calls.append(query)
        return Live.fetch() if Live.fetch else list(Live.found)

    Live.calls, Live.found, Live.fetch = [], [], None
    monkeypatch.setattr('apps.search.retrieval.live_search_and_ingest', fake)
    return Live


@pytest.fixture
def query_vector(monkeypatch):
    """Makes the semantic leg available, with the query embedded as `set(...)`."""
    holder = {'vector': None}
    monkeypatch.setattr('apps.search.embeddings.embed_query_within', lambda q, timeout: holder['vector'])
    return lambda vector: holder.__setitem__('vector', vector)


# --- local first -------------------------------------------------------------

def test_a_query_with_local_matches_never_touches_the_live_sites(auth_client, live):
    DocumentFactory(title='Kira', full_text='kira sözleşmesi')

    plain = auth_client.get(DOCS, {'q': 'kira'}).json()
    events = _events(auth_client.get(STREAM, {'q': 'kira'}))

    assert live.calls == []
    assert plain['live_search'] is False
    assert _stages(events) == ['db']
    assert events[-1]['live_search'] is False
    assert not SearchMiss.objects.exists()


def test_a_query_with_no_local_match_searches_the_live_sites_automatically(auth_client, live):
    DocumentFactory(title='İlgisiz', full_text='trafik kazası')

    def fetch():
        # Stored by the live leg while the request runs, as in real use.
        return [DocumentFactory(title='Canlıdan gelen', full_text='Ecrimisil (haksız işgal tazminatı) talebi.')]

    live.fetch = fetch

    events = _events(auth_client.get(STREAM, {'q': 'ecrimisil'}))

    assert live.calls == ['ecrimisil']
    assert _stages(events) == ['db', 'live']
    final = events[-1]
    assert (final['live_search'], final['live_added'], final['fallback'], final['count']) == (True, 1, False, 1)
    assert final['results'][0]['title'] == 'Canlıdan gelen'


def test_what_the_live_sites_return_is_shown_only_if_it_matches_the_query(auth_client, live):
    """The sites answer a several-word query with loosely related or merely
    recent decisions. Those are stored, but they are not results."""
    DocumentFactory(title='Yerel', full_text='Kira sözleşmesinin güncellenmesi talebi.')
    live.fetch = lambda: [
        DocumentFactory(title='Alakasız', full_text='Sosyal medya paylaşımı nedeniyle manevi tazminat; davadan feragat.'),
        DocumentFactory(title='Zayıf', full_text='Kira alacağı nedeniyle icra takibi.'),
        DocumentFactory(title='İlgili', full_text='Kira sözleşmesinin güncellenmesi ve kira bedelinin uyarlanması.'),
    ]

    final = _events(auth_client.get(STREAM, {'q': 'kira sozlesmesinin guncellenmesi', 'live': 'true'}))[-1]

    titles = [r['title'] for r in final['results']]
    assert 'Alakasız' not in titles
    assert set(titles[:2]) == {'Yerel', 'İlgili'}          # full matches first, wherever they came from
    assert titles[2:] == ['Zayıf']                         # a partial match ranks as one, not at the top
    assert (final['live_search'], final['live_added']) == (True, 2)
    assert Document.objects.filter(title='Alakasız').exists()   # kept in the index all the same


def test_live_results_that_do_not_match_leave_an_honest_empty_result(auth_client, live):
    live.fetch = lambda: [DocumentFactory(title='Alakasız', full_text='Sosyal medya paylaşımı nedeniyle manevi tazminat.')]
    body = auth_client.get(DOCS, {'q': 'ecrimisil'}).json()
    assert (body['count'], body['live_search'], body['live_added']) == (0, True, 0)


def test_nothing_local_and_nothing_live_is_an_honest_empty_result(auth_client, live):
    body = auth_client.get(DOCS, {'q': 'ecrimisil'}).json()
    assert (body['count'], body['live_search'], body['fallback']) == (0, True, False)


def test_a_miss_is_recorded_and_counted(auth_client, live):
    for query in ('Ecrimisil  Davası', 'ecrimisil davasi', 'ECRİMİSİL DAVASI'):
        auth_client.get(DOCS, {'q': query, 'doc_type': 'decision'})

    miss = SearchMiss.objects.get()
    assert (miss.normalized_query, miss.count, miss.doc_type) == ('ecrimisil davasi', 3, 'decision')
    assert miss.query == 'ECRİMİSİL DAVASI'  # as last typed


def test_live_search_can_be_requested_explicitly(auth_client, live):
    DocumentFactory(title='Yerel', full_text='kira sözleşmesi')
    newer = DocumentFactory(title='Yeni yayımlanan', full_text='kira tespiti')
    live.found = [newer]

    events = _events(auth_client.get(STREAM, {'q': 'kira', 'live': 'true'}))

    assert live.calls == ['kira']
    assert _stages(events) == ['db', 'live']
    final = events[-1]
    assert final['live_search'] is True and final['fallback'] is False
    assert sorted(r['title'] for r in final['results']) == ['Yeni yayımlanan', 'Yerel']
    assert final['count'] == 2  # the live hit was already indexed: listed once
    assert final['live_added'] == 0   # ...and so is not counted as new


def test_live_search_switch_turns_the_fallback_off(auth_client, live, settings):
    settings.LIVE_SEARCH_ENABLED = False
    events = _events(auth_client.get(STREAM, {'q': 'ecrimisil', 'live': 'true'}))
    assert live.calls == [] and _stages(events) == ['db']
    assert events[-1]['live_search'] is False


def test_the_threshold_for_going_live_is_configurable(auth_client, live, settings):
    settings.SEARCH_MIN_LOCAL_RESULTS = 3
    DocumentFactory(full_text='kira sözleşmesi')
    DocumentFactory(full_text='kira tespiti')
    auth_client.get(DOCS, {'q': 'kira'})
    assert live.calls == ['kira']

    DocumentFactory(full_text='kira bedeli')
    live.calls.clear()
    auth_client.get(DOCS, {'q': 'kira'})
    assert live.calls == []


def test_live_results_obey_the_same_filters(auth_client, live):
    danistay = SourceFactory(key='tr-danistay', name='Danıştay')
    live.fetch = lambda: [
        DocumentFactory(title='Yargıtay kararı', full_text='Ecrimisil: haksız işgal tazminatı.'),
        DocumentFactory(title='Danıştay kararı', full_text='Ecrimisil istemi, işgal nedeniyle tazminat.', source=danistay),
    ]

    body = auth_client.get(DOCS, {'q': 'ecrimisil', 'source': 'tr-danistay'}).json()
    assert [r['title'] for r in body['results']] == ['Danıştay kararı']


def test_a_number_lookup_that_misses_locally_asks_the_live_sites(auth_client, live, monkeypatch):
    source = SourceFactory()

    def fetch(query, **kwargs):
        live.calls.append(query)
        return [DocumentFactory(source=source, title='Getirilen', esas_no='2021/7042', karar_no='2022/567')]

    monkeypatch.setattr('apps.search.retrieval.live_search_and_ingest', fetch)

    events = _events(auth_client.get(STREAM, {'esas_no': '2021/7042', 'karar_no': '2022/567'}))

    assert live.calls == ['2021/7042 2022/567']
    assert _stages(events) == ['live']
    assert [r['title'] for r in events[-1]['results']] == ['Getirilen']


def test_a_number_lookup_that_hits_locally_stays_local(auth_client, live):
    DocumentFactory(title='Elimizde', esas_no='2021/7042')
    events = _events(auth_client.get(STREAM, {'esas_no': '2021/7042'}))
    assert live.calls == [] and _stages(events) == []
    assert [r['title'] for r in events[-1]['results']] == ['Elimizde']


def test_browsing_with_no_query_and_no_number_never_goes_live(auth_client, live):
    events = _events(auth_client.get(STREAM, {'doc_type': 'decision'}))
    assert live.calls == [] and _stages(events) == []


# --- matching ----------------------------------------------------------------

def test_a_word_matches_its_inflected_forms(auth_client):
    DocumentFactory(title='A', full_text='Kiracının tahliyesi istenmiştir.')
    DocumentFactory(title='B', full_text='Kiralananın teslimi.')
    DocumentFactory(title='C', full_text='Trafik kazası.')
    assert sorted(_titles(auth_client.get(DOCS, {'q': 'kira'}))) == ['A', 'B']


def test_an_inflected_query_matches_the_same_word_in_another_form(auth_client):
    """Turkish stemming, not prefix matching: neither form starts with the other."""
    DocumentFactory(title='Hedef', full_text='Sözleşmelerin yorumu tarafların iradesine göre yapılır.')
    assert _titles(auth_client.get(DOCS, {'q': 'sözleşmesi'})) == ['Hedef']


def test_a_two_letter_word_matches_whole_words_only(auth_client):
    DocumentFactory(title='İş', full_text='İş sözleşmesinin feshi.')
    DocumentFactory(title='İşaret', full_text='Trafik işaretleri.')
    assert _titles(auth_client.get(DOCS, {'q': 'iş'})) == ['İş']


def test_stopwords_in_a_question_do_not_block_a_match(auth_client):
    DocumentFactory(title='Hedef', full_text='Kiracı kira bedelini ödemezse temerrüde düşer.')
    body = auth_client.get(DOCS, {'q': 'kiracı kira bedelini ödemezse ne olur'}).json()
    assert [r['title'] for r in body['results']] == ['Hedef']
    assert body['fallback'] is False  # "ne" and "olur" are not required terms


@pytest.mark.parametrize('word,root', [
    ('sozlesmesi', 'sozlesme'), ('sozlesmelerin', 'sozlesme'), ('sozlesmeler', 'sozlesme'),
    ('guncellenmesi', 'guncellenme'), ('kiracinin', 'kiraci'), ('tazminati', 'tazminat'),
    ('kira', 'kira'), ('ceza', 'ceza'), ('dava', 'dava'),      # too short to trim
    ('karar', 'karar'),                                         # no ending to trim
    ('2021', '2021'), ('7042', '7042'),                         # numbers are left alone
])
def test_root_of(word, root):
    from apps.search.text import root_of

    assert root_of(word) == root


@pytest.mark.parametrize('query,text', [
    ('sözleşmesi', 'Sözleşmelerin yorumu.'),
    ('sözleşmelerin', 'Kira sözleşmesi.'),
    ('tazminatı', 'Manevi tazminat talebi.'),
    ('güncellenmesi', 'Bedelin güncellenmesine karar verildi.'),
    ('kiracının', 'Kiracı temerrüde düşmüştür.'),
])
def test_differently_inflected_forms_of_a_word_find_each_other(auth_client, query, text):
    DocumentFactory(title='Hedef', full_text=text)
    DocumentFactory(title='İlgisiz', full_text='Trafik kazası.')
    assert _titles(auth_client.get(DOCS, {'q': query})) == ['Hedef']


def test_query_terms_drops_noise_and_duplicates():
    assert query_terms('Kira ve KİRA bedeli, bir "güncelleme" için?') == [
        ('Kira', 'kira'), ('bedeli', 'bedeli'), ('güncelleme', 'guncelleme'),
    ]
    assert query_terms('ve ile bir') == []
    assert query_terms("'; DROP TABLE x; --") == [('DROP', 'drop'), ('TABLE', 'table')]
    assert len(query_terms(' '.join(f'kelime{i}' for i in range(40)))) == 12


@pytest.mark.parametrize('query', ["kira' & !x", 'a:* | b', '((()))', '"', '\\', "''''", '!!!', 'kira <-> bedel'])
def test_punctuation_in_a_query_is_never_a_query_syntax_error(auth_client, query):
    DocumentFactory(full_text='kira bedeli')
    assert auth_client.get(DOCS, {'q': query}).status_code == 200


# --- ordering ----------------------------------------------------------------

def test_documents_with_every_term_come_before_partial_matches(auth_client):
    DocumentFactory(title='Yalnız kira', full_text='kira kira kira kira kira kira')
    DocumentFactory(title='İkisi de', full_text='Kira bedelinin tahliye öncesi ödenmesi.')
    DocumentFactory(title='Yalnız tahliye', full_text='tahliye tahliye tahliye')

    body = auth_client.get(DOCS, {'q': 'kira tahliye'}).json()

    assert body['results'][0]['title'] == 'İkisi de'
    assert body['count'] == 3 and body['fallback'] is False


def test_fallback_means_no_document_has_every_term(auth_client):
    DocumentFactory(title='Yalnız kira', full_text='kira sözleşmesi')
    body = auth_client.get(DOCS, {'q': 'kira kamulaştırma'}).json()
    assert [r['title'] for r in body['results']] == ['Yalnız kira']
    assert body['fallback'] is True


def test_a_title_match_outranks_a_body_match(auth_client):
    DocumentFactory(title='Genel hükümler', full_text='Bu kararda ecrimisil konusu tartışılmıştır.')
    DocumentFactory(title='Ecrimisil davası', full_text='Davanın konusu aşağıda açıklanmıştır.')
    assert _titles(auth_client.get(DOCS, {'q': 'ecrimisil'}))[0] == 'Ecrimisil davası'


def test_a_case_number_in_the_query_puts_that_decision_first(auth_client):
    DocumentFactory(title='Çok alakalı', full_text='kira kira kira 2021/7042 sayılı karara atıf')
    DocumentFactory(title='Aranan karar', esas_no='2021/7042', full_text='Bambaşka bir metin.')
    assert _titles(auth_client.get(DOCS, {'q': '2021/7042 kira'}))[0] == 'Aranan karar'


def test_only_the_most_recent_matches_are_scored(auth_client, monkeypatch):
    monkeypatch.setattr(retrieval, 'RANK_POOL', 2)
    DocumentFactory(title='eski', full_text='kira kira kira', decision_date=date(2010, 1, 1))
    DocumentFactory(title='orta', full_text='kira bedeli', decision_date=date(2020, 1, 1))
    DocumentFactory(title='yeni', full_text='kira tespiti', decision_date=date(2025, 1, 1))
    assert sorted(_titles(auth_client.get(DOCS, {'q': 'kira'}))) == ['orta', 'yeni']


# --- the semantic leg --------------------------------------------------------

def test_semantic_matches_join_lexical_ones(auth_client, query_vector):
    DocumentFactory(title='Kelime eşleşmesi', full_text='kira sözleşmesinin feshi', embedding=unit(5))
    DocumentFactory(title='Anlamca yakın', full_text='Mecurun boşaltılması talebi.', embedding=unit(0, 0.1))
    DocumentFactory(title='Alakasız', full_text='Vergi cezası.', embedding=unit(9))
    query_vector(unit(0))

    body = auth_client.get(DOCS, {'q': 'kira'}).json()

    titles = [r['title'] for r in body['results']]
    assert 'Kelime eşleşmesi' in titles and 'Anlamca yakın' in titles
    assert body['semantic'] is True


def test_a_document_found_by_both_legs_ranks_first(auth_client, query_vector):
    # 'Yalnız kelime' is the better lexical match but semantically unrelated
    # (orthogonal: distance 1), so it gets no credit from the semantic leg.
    DocumentFactory(title='Yalnız kelime', full_text='kira kira kira kira', embedding=unit(7))
    DocumentFactory(title='Her ikisi', full_text='kira', embedding=unit(0, 0.05))
    DocumentFactory(title='Yalnız anlam', full_text='mecur', embedding=unit(0, 0.02))
    query_vector(unit(0))
    assert _titles(auth_client.get(DOCS, {'q': 'kira'}))[0] == 'Her ikisi'


def test_with_no_lexical_match_only_close_semantic_matches_count(auth_client, query_vector, live, settings):
    settings.SEARCH_SEMANTIC_MAX_DISTANCE = 0.5
    settings.SEARCH_SEMANTIC_ONLY_MAX_DISTANCE = 0.1
    DocumentFactory(title='Yakın', full_text='Mecurun boşaltılması.', embedding=unit(0, 0.2))    # distance ≈ 0.02
    DocumentFactory(title='Uzak', full_text='Vergi cezası.', embedding=unit(0, 0.8))             # distance = 0.4
    query_vector(unit(0))

    body = auth_client.get(DOCS, {'q': 'ecrimisil'}).json()

    assert [r['title'] for r in body['results']] == ['Yakın']
    assert (body['semantic'], body['fallback'], body['live_search']) == (True, True, False)
    assert live.calls == []


def test_distant_neighbours_alone_do_not_count_as_a_result(auth_client, query_vector, live):
    """Every query has nearest neighbours; that is not evidence we hold anything relevant."""
    DocumentFactory(title='Uzak', full_text='Vergi cezası.', embedding=unit(3))
    query_vector(unit(0))
    body = auth_client.get(DOCS, {'q': 'ecrimisil'}).json()
    assert body['count'] == 0 and live.calls == ['ecrimisil']


def test_search_runs_on_the_lexical_leg_when_the_model_is_not_ready(auth_client):
    DocumentFactory(title='Kira', full_text='kira')   # conftest: query embedding unavailable
    body = auth_client.get(DOCS, {'q': 'kira'}).json()
    assert _titles_of(body) == ['Kira'] and body['semantic'] is False


def test_newest_sort_and_phrase_search_skip_the_semantic_leg(auth_client, monkeypatch):
    monkeypatch.setattr('apps.search.embeddings.embed_query_within',
                        lambda q, timeout: pytest.fail('semantic leg must not run'))
    DocumentFactory(full_text='kira bedeli')
    assert auth_client.get(DOCS, {'q': 'kira', 'sort': 'newest'}).json()['semantic'] is False
    assert auth_client.get(DOCS, {'q': '"kira bedeli"'}).json()['semantic'] is False


def _titles_of(body):
    return [row['title'] for row in body['results']]


# --- newest sort -------------------------------------------------------------

def test_newest_sort_prefers_documents_with_every_term(auth_client):
    DocumentFactory(title='İkisi, eski', full_text='kira tahliye', decision_date=date(2015, 1, 1))
    DocumentFactory(title='İkisi, yeni', full_text='tahliye ve kira', decision_date=date(2024, 1, 1))
    DocumentFactory(title='Biri, en yeni', full_text='kira', decision_date=date(2026, 1, 1))
    body = auth_client.get(DOCS, {'q': 'kira tahliye', 'sort': 'newest'}).json()
    assert _titles_of(body) == ['İkisi, yeni', 'İkisi, eski']
    assert body['fallback'] is False


# --- paging ------------------------------------------------------------------

def test_stream_pages_through_the_result_set(auth_client):
    for i in range(45):
        DocumentFactory(full_text=f'kira {"x" * (i + 1)}', decision_date=date(2020, 1, 1))

    first = _events(auth_client.get(STREAM, {'q': 'kira'}))[-1]
    third = _events(auth_client.get(STREAM, {'q': 'kira', 'page': 3}))[-1]
    beyond = _events(auth_client.get(STREAM, {'q': 'kira', 'page': 99}))[-1]
    junk = _events(auth_client.get(STREAM, {'q': 'kira', 'page': 'abc'}))[-1]

    assert (first['count'], first['num_pages'], first['page'], len(first['results'])) == (45, 3, 1, 20)
    assert (third['page'], len(third['results'])) == (3, 5)
    assert beyond['page'] == 3 and junk['page'] == 1
    ids = {r['id'] for r in first['results']} | {r['id'] for r in third['results']}
    assert len(ids) == 25  # no result repeated across pages


def test_more_available_reports_a_full_result_window(auth_client, monkeypatch):
    monkeypatch.setattr(retrieval, 'RESULT_WINDOW', 3)
    for i in range(5):
        DocumentFactory(full_text=f'kira {"x" * (i + 1)}')
    assert auth_client.get(DOCS, {'q': 'kira'}).json()['more_available'] is True
    assert auth_client.get(DOCS, {'q': 'kiraxx'}).json()['more_available'] is False


# --- chat grounding ----------------------------------------------------------

def test_chat_grounding_is_local_first_too(live):
    DocumentFactory(title='Yerel', full_text='kira sözleşmesi')
    events = list(retrieval.retrieve_with_progress('kira sözleşmesi feshedilirse'))
    assert [payload for kind, payload in events if kind == 'progress'] == ['db']
    assert [d.title for d in events[-1][1]] == ['Yerel']
    assert live.calls == []


def test_chat_grounding_goes_live_only_when_the_index_has_nothing(live):
    live.fetch = lambda: [
        DocumentFactory(title='Canlı', full_text='Ecrimisil, haksız işgal tazminatıdır.'),
        DocumentFactory(title='Alakasız', full_text='Sosyal medya paylaşımı nedeniyle manevi tazminat.'),
    ]
    events = list(retrieval.retrieve_with_progress('ecrimisil'))
    assert [payload for kind, payload in events if kind == 'progress'] == ['db', 'live']
    assert [d.title for d in events[-1][1]] == ['Canlı']       # the unrelated one is not handed to the model
    assert SearchMiss.objects.filter(normalized_query='ecrimisil').exists()


def test_chat_grounding_has_nothing_when_the_sites_return_only_unrelated_decisions(live):
    live.fetch = lambda: [DocumentFactory(title='Alakasız', full_text='Sosyal medya paylaşımı nedeniyle manevi tazminat.')]
    assert retrieval.retrieve('ecrimisil') == []


# --- questions typed in full -------------------------------------------------

def test_a_document_with_most_of_a_questions_terms_beats_one_repeating_a_single_term(auth_client):
    DocumentFactory(title='Tek kelime', full_text='kira ' * 60)
    DocumentFactory(title='Çoğu kelime', full_text='Kiracı kira bedelini ödemediğinde kiraya veren ihtar çeker.')

    body = auth_client.get(DOCS, {'q': 'kiracı kira bedelini ödemezse kiraya veren ne yapabilir'}).json()

    assert _titles_of(body) == ['Çoğu kelime', 'Tek kelime']
    assert body['fallback'] is True     # no document has every term, and the page says so


def test_the_rarest_terms_are_the_last_to_be_given_up(auth_client):
    for i in range(6):   # "dava" is everywhere; "ecrimisil" is in one document
        DocumentFactory(title=f'Sıradan {i}', full_text=f'Dava açılmıştır, dava {"x" * (i + 1)} reddedilmiştir, dava dava.')
    DocumentFactory(title='Özgül', full_text='Ecrimisil talebi hakkında karar verilmiştir.')

    body = auth_client.get(DOCS, {'q': 'ecrimisil dava'}).json()

    assert _titles_of(body)[0] == 'Özgül'
    assert body['fallback'] is True


def test_a_term_that_matches_nothing_does_not_sink_the_rest(auth_client):
    DocumentFactory(title='Hedef', full_text='Kira bedelinin tespiti davası.')
    DocumentFactory(title='Yalnız kira', full_text='Kira.')
    body = auth_client.get(DOCS, {'q': 'kira bedeli tespiti zzzyokboyle'}).json()
    assert _titles_of(body)[0] == 'Hedef'
    assert body['fallback'] is True     # one typed term is in no document


def test_question_scaffolding_words_are_not_search_terms():
    assert [folded for _, folded in query_terms('Peki kira artışı hakkında ne yapabilirim, nedir?')] == ['kira', 'artisi']
