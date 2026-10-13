"""Search filters, sorting, duplicate collapsing and the document page.

How results are *ranked* for a free-text query is rebuilt in Phase 3 and is
tested there; what is pinned here is which documents qualify at all.
"""

import json
from datetime import date

import pytest

from apps.documents.models import CitationLink, Document, LegislationArticle

from .factories import DocumentFactory, SourceFactory, SourceTypeFactory

pytestmark = pytest.mark.django_db

DOCS = '/api/v1/documents/'


def _titles(response):
    return [row['title'] for row in response.json()['results']]


@pytest.fixture
def danistay():
    return SourceFactory(key='tr-danistay', name='Danıştay')


@pytest.fixture
def mevzuat():
    return SourceFactory(
        key='tr-mevzuat', name='mevzuat.gov.tr',
        source_type=SourceTypeFactory(key='legislation', name='Mevzuat'),
    )


# --- access ------------------------------------------------------------------

@pytest.mark.parametrize('path', ['', 'search-stream/', 'chambers/', 'norm-types/'])
def test_document_endpoints_require_authentication(api_client, path):
    assert api_client.get(f'{DOCS}{path}').status_code == 401


def test_document_detail_requires_authentication(api_client):
    assert api_client.get(f'{DOCS}{DocumentFactory().id}/').status_code == 401


# --- filters (no query text) -------------------------------------------------

def test_browse_without_a_query_lists_everything_newest_first(auth_client):
    DocumentFactory(title='eski', decision_date=date(2020, 1, 1))
    DocumentFactory(title='yeni', decision_date=date(2025, 1, 1))
    response = auth_client.get(DOCS)
    assert _titles(response) == ['yeni', 'eski']
    body = response.json()
    assert (body['count'], body['fallback'], body['deep_search']) == (2, False, False)


def test_filter_by_document_type(auth_client, mevzuat):
    DocumentFactory(title='karar')
    DocumentFactory(title='kanun', source=mevzuat, doc_type='legislation')
    assert _titles(auth_client.get(DOCS, {'doc_type': 'decision'})) == ['karar']
    assert _titles(auth_client.get(DOCS, {'doc_type': 'legislation'})) == ['kanun']


def test_filter_by_source(auth_client, danistay):
    DocumentFactory(title='yargıtay kararı')
    DocumentFactory(title='danıştay kararı', source=danistay)
    assert _titles(auth_client.get(DOCS, {'source': 'tr-danistay'})) == ['danıştay kararı']


def test_filter_by_chamber(auth_client):
    DocumentFactory(title='üçüncü', court_chamber='3. Hukuk Dairesi')
    DocumentFactory(title='dokuzuncu', court_chamber='9. Hukuk Dairesi')
    assert _titles(auth_client.get(DOCS, {'chamber': '9. Hukuk Dairesi'})) == ['dokuzuncu']


def test_filter_by_date_range_is_inclusive(auth_client):
    DocumentFactory(title='önce', decision_date=date(2023, 12, 31))
    DocumentFactory(title='başta', decision_date=date(2024, 1, 1))
    DocumentFactory(title='sonda', decision_date=date(2024, 12, 31))
    DocumentFactory(title='sonra', decision_date=date(2025, 1, 1))
    response = auth_client.get(DOCS, {'date_from': '2024-01-01', 'date_to': '2024-12-31'})
    assert sorted(_titles(response)) == ['başta', 'sonda']


def test_filter_by_norm_type(auth_client, mevzuat):
    DocumentFactory(title='kanun', source=mevzuat, doc_type='legislation', norm_type='Kanunlar')
    DocumentFactory(title='yönetmelik', source=mevzuat, doc_type='legislation', norm_type='Yönetmelikler')
    assert _titles(auth_client.get(DOCS, {'norm_type': 'Kanunlar'})) == ['kanun']


def test_esas_and_karar_number_lookup_is_exact(auth_client):
    DocumentFactory(title='aranan', esas_no='2021/7042', karar_no='2022/567')
    DocumentFactory(title='benzer', esas_no='2021/70420', karar_no='2022/5670')

    assert _titles(auth_client.get(DOCS, {'esas_no': '2021/7042'})) == ['aranan']
    assert _titles(auth_client.get(DOCS, {'karar_no': '2022/567'})) == ['aranan']
    assert _titles(auth_client.get(DOCS, {'esas_no': '2021/7042', 'karar_no': '2022/567'})) == ['aranan']
    assert _titles(auth_client.get(DOCS, {'esas_no': '2021/7042', 'karar_no': '1999/1'})) == []


def test_filters_combine(auth_client, danistay):
    DocumentFactory(title='hedef', source=danistay, court_chamber='4. Daire', decision_date=date(2024, 6, 1))
    DocumentFactory(title='başka daire', source=danistay, court_chamber='7. Daire', decision_date=date(2024, 6, 1))
    DocumentFactory(title='başka yıl', source=danistay, court_chamber='4. Daire', decision_date=date(2019, 6, 1))
    response = auth_client.get(DOCS, {'source': 'tr-danistay', 'chamber': '4. Daire', 'date_from': '2024-01-01'})
    assert _titles(response) == ['hedef']


# --- query text --------------------------------------------------------------

def test_query_matches_text_typed_without_turkish_characters(auth_client):
    DocumentFactory(title='Kira', full_text='Kira bedelinin güncellenmesi talebi.')
    DocumentFactory(title='İlgisiz', full_text='Trafik kazasından doğan tazminat.')
    for query in ('güncellenmesi', 'guncellenmesi', 'GÜNCELLENMESİ'):
        assert _titles(auth_client.get(DOCS, {'q': query})) == ['Kira'], query


def test_query_matches_esas_and_karar_numbers(auth_client):
    DocumentFactory(title='numaralı', esas_no='2021/7042', full_text='metin')
    DocumentFactory(title='diğer', esas_no='2019/11', full_text='metin')
    assert _titles(auth_client.get(DOCS, {'q': '2021/7042'})) == ['numaralı']


def test_quoted_phrase_must_appear_verbatim(auth_client):
    DocumentFactory(title='bitişik', full_text='Dava konusu kira bedeli uyuşmazlığıdır.')
    DocumentFactory(title='ayrık', full_text='Kira ilişkisinde bedeli ödeme borcu.')
    response = auth_client.get(DOCS, {'q': '"kira bedeli"'})
    assert _titles(response) == ['bitişik']
    assert response.json()['fallback'] is False


def test_quoted_phrase_folds_turkish_characters(auth_client):
    DocumentFactory(title='hedef', full_text='Sözleşmenin feshi ihbarı tebliğ edilmiştir.')
    assert _titles(auth_client.get(DOCS, {'q': '"sozlesmenin feshi"'})) == ['hedef']


def test_query_respects_filters(auth_client, danistay):
    DocumentFactory(title='yargıtay', full_text='kira sözleşmesi')
    DocumentFactory(title='danıştay', full_text='kira sözleşmesi', source=danistay)
    assert _titles(auth_client.get(DOCS, {'q': 'kira', 'source': 'tr-danistay'})) == ['danıştay']


def test_fallback_flag_reports_too_few_exact_matches(auth_client):
    DocumentFactory(full_text='kira sözleşmesi feshi')
    few = auth_client.get(DOCS, {'q': 'kira'}).json()
    assert few['fallback'] is True

    for _ in range(3):
        DocumentFactory(full_text='kira sözleşmesi feshi')
    enough = auth_client.get(DOCS, {'q': 'kira'}).json()
    assert enough['fallback'] is False


def test_query_with_no_match_returns_nothing(auth_client):
    DocumentFactory(full_text='kira sözleşmesi')
    body = auth_client.get(DOCS, {'q': 'kamulaştırma'}).json()
    assert (body['count'], body['results']) == (0, [])


def test_live_results_are_merged_into_the_response(auth_client, monkeypatch):
    live_doc = DocumentFactory(title='canlı kaynaktan', full_text='kira tespiti davası')
    DocumentFactory(title='yerel', full_text='kira sözleşmesi')
    monkeypatch.setattr('apps.search.retrieval.live_search_and_ingest', lambda *a, **kw: [live_doc])
    assert sorted(_titles(auth_client.get(DOCS, {'q': 'kira'}))) == ['canlı kaynaktan', 'yerel']


def test_newest_sort_orders_by_date_and_skips_the_rerank(auth_client):
    DocumentFactory(title='eski', full_text='kira kira kira', decision_date=date(2019, 1, 1))
    DocumentFactory(title='yeni', full_text='kira', decision_date=date(2025, 1, 1))
    response = auth_client.get(DOCS, {'q': 'kira', 'sort': 'newest'})
    assert _titles(response) == ['yeni', 'eski']
    assert response.json()['deep_search'] is False


def test_relevance_sort_reports_the_rerank(auth_client):
    DocumentFactory(full_text='kira')
    assert auth_client.get(DOCS, {'q': 'kira'}).json()['deep_search'] is True


# --- duplicates and snippets -------------------------------------------------

def test_identical_decisions_collapse_into_one_result_with_a_count(auth_client):
    text = 'Seri dava: aynı gerekçeyle verilen karar.'
    DocumentFactory(title='ilk', full_text=text, decision_date=date(2025, 1, 2))
    DocumentFactory(title='ikinci', full_text=text, decision_date=date(2025, 1, 1))
    DocumentFactory(title='farklı', full_text='Bambaşka bir karar.', decision_date=date(2024, 1, 1))

    body = auth_client.get(DOCS).json()

    assert body['count'] == 2
    assert [(r['title'], r['duplicate_count']) for r in body['results']] == [('ilk', 2), ('farklı', 1)]


def test_decisions_differing_only_in_numbers_count_as_duplicates(auth_client):
    DocumentFactory(full_text='Davacı 15.000 TL alacağın tahsilini istemiştir. Esas 2021/100.')
    DocumentFactory(full_text='Davacı 27.500 TL alacağın tahsilini istemiştir. Esas 2021/101.')
    assert auth_client.get(DOCS).json()['count'] == 1


def test_snippet_is_centred_on_the_query(auth_client):
    text = ('Giriş. ' * 60) + 'Uyuşmazlık kamulaştırma bedelinin tespitine ilişkindir. ' + ('Sonuç. ' * 60)
    DocumentFactory(full_text=text)
    snippet = auth_client.get(DOCS, {'q': 'kamulaştırma'}).json()['results'][0]['snippet']
    assert 'kamulaştırma' in snippet
    assert snippet.startswith('…') and snippet.endswith('…')
    assert len(snippet) < 400


def test_results_are_paginated_twenty_at_a_time(auth_client):
    for i in range(23):
        DocumentFactory(full_text=f'farklı metin {"x" * i}')
    first = auth_client.get(DOCS).json()
    second = auth_client.get(DOCS, {'page': 2}).json()
    assert (first['count'], len(first['results']), len(second['results'])) == (23, 20, 3)


# --- filter option lists -----------------------------------------------------

def test_chamber_list_comes_from_indexed_decisions(auth_client, danistay):
    DocumentFactory(court_chamber='9. Hukuk Dairesi')
    DocumentFactory(court_chamber='3. Hukuk Dairesi')
    DocumentFactory(court_chamber='3. Hukuk Dairesi')
    DocumentFactory(court_chamber='4. Daire', source=danistay)
    DocumentFactory(court_chamber='')

    everything = auth_client.get(f'{DOCS}chambers/').json()['chambers']
    yargitay_only = auth_client.get(f'{DOCS}chambers/', {'source': 'tr-yargitay'}).json()['chambers']

    assert everything == ['3. Hukuk Dairesi', '4. Daire', '9. Hukuk Dairesi']
    assert yargitay_only == ['3. Hukuk Dairesi', '9. Hukuk Dairesi']


def test_norm_type_list_comes_from_indexed_legislation(auth_client, mevzuat):
    DocumentFactory(source=mevzuat, doc_type='legislation', norm_type='Kanunlar')
    DocumentFactory(source=mevzuat, doc_type='legislation', norm_type='Yönetmelikler')
    DocumentFactory(source=mevzuat, doc_type='legislation', norm_type='')
    DocumentFactory(norm_type='Kararda olmamalı')  # a decision, so not listed
    assert auth_client.get(f'{DOCS}norm-types/').json()['norm_types'] == ['Kanunlar', 'Yönetmelikler']


# --- document page -----------------------------------------------------------

def test_document_detail_includes_full_text_articles_and_citations(auth_client, mevzuat):
    law = DocumentFactory(title='Türk Borçlar Kanunu', source=mevzuat, doc_type='legislation')
    article = LegislationArticle.objects.create(document=law, article_no='315', text='Kiracı, …')
    cited = DocumentFactory(title='Emsal karar')
    decision = DocumentFactory(title='Tahliye kararı', full_text='Tam metin burada.')
    CitationLink.objects.create(from_document=decision, to_document=cited)
    CitationLink.objects.create(from_document=decision, to_article=article)

    body = auth_client.get(f'{DOCS}{decision.id}/').json()
    law_body = auth_client.get(f'{DOCS}{law.id}/').json()

    assert body['full_text'] == 'Tam metin burada.'
    assert body['source_name'] == 'Yargıtay'
    refs = {(c.get('to_document_title'), c['to_article_ref']) for c in body['citations_out']}
    assert refs == {('Emsal karar', None), (None, 'Türk Borçlar Kanunu md.315')}
    assert [a['article_no'] for a in law_body['articles']] == ['315']


def test_unknown_document_is_404(auth_client):
    assert auth_client.get(f'{DOCS}00000000-0000-0000-0000-000000000000/').status_code == 404


# --- streaming search --------------------------------------------------------

def _events(response):
    body = b''.join(response.streaming_content).decode('utf-8')
    return [json.loads(frame[len('data: '):]) for frame in body.strip().split('\n\n')]


def test_stream_reports_each_stage_then_the_results(auth_client):
    DocumentFactory(title='Kira', full_text='kira sözleşmesi')
    events = _events(auth_client.get(f'{DOCS}search-stream/', {'q': 'kira', 'doc_type': 'decision'}))

    assert [e.get('stage') for e in events if e['type'] == 'progress'] == ['db', 'live', 'rerank']
    final = events[-1]
    assert final['type'] == 'results'
    assert (final['count'], final['fallback'], final['deep_search']) == (1, True, True)
    assert final['results'][0]['title'] == 'Kira'


def test_stream_without_a_query_returns_results_with_no_progress(auth_client):
    DocumentFactory()
    events = _events(auth_client.get(f'{DOCS}search-stream/'))
    assert [e['type'] for e in events] == ['results']


def test_stream_applies_the_same_filters_as_plain_search(auth_client, danistay):
    DocumentFactory(title='yargıtay', full_text='kira')
    DocumentFactory(title='danıştay', full_text='kira', source=danistay)
    params = {'q': 'kira', 'source': 'tr-danistay'}

    streamed = _events(auth_client.get(f'{DOCS}search-stream/', params))[-1]['results']
    plain = auth_client.get(DOCS, params).json()['results']

    assert [r['id'] for r in streamed] == [r['id'] for r in plain]


def test_stream_caps_results_at_twenty_but_reports_the_full_count(auth_client):
    for i in range(23):
        DocumentFactory(full_text=f'farklı metin {"x" * i}')
    final = _events(auth_client.get(f'{DOCS}search-stream/'))[-1]
    assert (final['count'], len(final['results'])) == (23, 20)


def test_live_hits_are_not_duplicated_when_already_indexed(auth_client, monkeypatch):
    doc = DocumentFactory(title='tek', full_text='kira')
    monkeypatch.setattr('apps.search.retrieval.live_search_and_ingest', lambda *a, **kw: [doc])
    assert _titles(auth_client.get(DOCS, {'q': 'kira'})) == ['tek']
    assert Document.objects.count() == 1


# --- derived search fields ---------------------------------------------------

def test_search_fields_are_derived_on_save_without_the_caller_setting_them(auth_client):
    """Rows created by the seed command or the admin set neither field."""
    doc = Document.objects.create(
        source=SourceFactory(), external_id='elle', title='Kira Tespiti', doc_type='decision',
        full_text='Kira bedelinin güncellenmesi.',
    )
    assert doc.normalized_text == 'kira tespiti kira bedelinin guncellenmesi.'
    assert len(doc.content_hash) == 64
    assert _titles(auth_client.get(DOCS, {'q': 'guncellenmesi'})) == ['Kira Tespiti']


def test_search_fields_follow_an_edit_to_the_text(auth_client):
    doc = DocumentFactory(title='Eski', full_text='kira')
    old_hash = doc.content_hash

    doc.full_text = 'Kamulaştırma bedeli.'
    doc.save(update_fields=['full_text'])
    doc.refresh_from_db()

    assert 'kamulastirma' in doc.normalized_text
    assert doc.content_hash != old_hash


def test_seed_command_produces_searchable_documents(auth_client):
    from django.core.management import call_command

    call_command('seed_sample_data', verbosity=0)
    assert auth_client.get(DOCS, {'q': 'kira'}).json()['count'] >= 1
