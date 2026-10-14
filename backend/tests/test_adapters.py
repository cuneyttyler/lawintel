"""Each adapter parsed against a real response recorded from its site
(tests/fixtures/adapters/, refreshed with tests/record_adapter_fixtures.py).

The replayed tests catch a mistake in our parsing. They cannot catch a site
changing its format — that is what the `live` tests at the bottom are for;
they hit the real sites and only run with `pytest -m live`.
"""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from apps.search.adapters import (
    ADAPTER_REGISTRY,
    AymAdapter,
    CrawlUnit,
    DanistayAdapter,
    EmsalAdapter,
    MevzuatAdapter,
    RateLimited,
    SourceUnavailable,
    YargitayAdapter,
    _strip_html,
)

FIXTURES = Path(__file__).parent / 'fixtures' / 'adapters'


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding='utf-8')


def _looks_like_clean_text(text: str) -> bool:
    return bool(text.strip()) and '<' not in text and '&lt;' not in text and '&nbsp;' not in text


@pytest.fixture(autouse=True)
def no_crawl_delay(monkeypatch):
    monkeypatch.setattr('apps.search.adapters.time.sleep', lambda seconds: None)


def test_every_registered_source_has_an_adapter_with_a_matching_key():
    assert set(ADAPTER_REGISTRY) == {'tr-yargitay', 'tr-emsal', 'tr-danistay', 'tr-mevzuat', 'tr-aym'}
    for key, adapter_cls in ADAPTER_REGISTRY.items():
        assert adapter_cls.source_key == key


def test_strip_html_drops_style_and_script_content():
    raw = '<style>p { color: red }</style><p>Karar&nbsp;metni<br/>ikinci satır</p><script>alert(1)</script>'
    assert _strip_html(raw) == 'Karar\xa0metni\nikinci satır'


# --- Yargıtay ----------------------------------------------------------------

@respx.mock
def test_yargitay_search_parses_rows():
    route = respx.post(f'{YargitayAdapter.BASE_URL}/aramalist').mock(
        return_value=httpx.Response(200, text=_fixture('yargitay_search.json')),
    )
    results = YargitayAdapter().live_search('kira', {}, limit=2)

    assert json.loads(route.calls.last.request.content) == {
        'data': {'arananKelime': 'kira', 'pageSize': 2, 'pageNumber': 1},
    }
    recorded = json.loads(_fixture('yargitay_search.json'))['data']['data']
    assert [r.external_id for r in results] == [row['id'] for row in recorded]
    first = results[0]
    assert first.metadata['court_chamber'] == recorded[0]['daire']
    assert first.metadata['esas_no'] == recorded[0]['esasNo']
    assert first.metadata['karar_no'] == recorded[0]['kararNo']
    assert isinstance(first.metadata['decision_date'], date)
    assert first.url.endswith(f"getDokuman?id={recorded[0]['id']}")


@respx.mock
def test_yargitay_document_becomes_clean_text_with_search_metadata():
    respx.get(f'{YargitayAdapter.BASE_URL}/getDokuman').mock(
        return_value=httpx.Response(200, text=_fixture('yargitay_document.json')),
    )
    meta = {'court_chamber': '6. Hukuk Dairesi', 'esas_no': '2014/10939', 'karar_no': '2014/12542',
            'decision_date': date(2014, 11, 17)}
    doc = YargitayAdapter().fetch_document('97490900', metadata=meta)

    assert doc.doc_type == 'decision'
    assert _looks_like_clean_text(doc.full_text)
    assert len(doc.full_text) > 500
    assert (doc.court_chamber, doc.esas_no, doc.karar_no, doc.decision_date) == (
        '6. Hukuk Dairesi', '2014/10939', '2014/12542', date(2014, 11, 17))


@respx.mock
def test_yargitay_bulk_crawl_fetches_each_row_and_stops_on_an_empty_page():
    search = json.loads(_fixture('yargitay_search.json'))
    empty = {'data': {'data': []}}
    respx.post(f'{YargitayAdapter.BASE_URL}/aramalist').mock(
        side_effect=[httpx.Response(200, json=search), httpx.Response(200, json=empty)],
    )
    doc_route = respx.get(f'{YargitayAdapter.BASE_URL}/getDokuman').mock(
        return_value=httpx.Response(200, text=_fixture('yargitay_document.json')),
    )
    docs = list(YargitayAdapter().bulk_crawl('kira', max_pages=5, page_size=2))

    assert [d.external_id for d in docs] == [row['id'] for row in search['data']['data']]
    assert doc_route.call_count == 2


def test_yargitay_bulk_crawl_needs_a_keyword():
    assert list(YargitayAdapter().bulk_crawl(None)) == []


# --- Danıştay ----------------------------------------------------------------

@respx.mock
def test_danistay_search_sends_keywords_as_or_terms():
    route = respx.post(f'{DanistayAdapter.BASE_URL}/aramalist').mock(
        return_value=httpx.Response(200, text=_fixture('danistay_search.json')),
    )
    results = DanistayAdapter().live_search('vergi cezası nasıl iptal edilir', {}, limit=2)

    sent = json.loads(route.calls.last.request.content)['data']
    assert sent['andKelimeler'] == []
    assert sent['orKelimeler'] == ['"vergi"', '"cezasi"', '"iptal"']  # stopwords dropped

    recorded = json.loads(_fixture('danistay_search.json'))['data']['data']
    assert [r.external_id for r in results] == [row['id'] for row in recorded]
    assert results[0].metadata['court_chamber'] == recorded[0]['daireKurul']
    assert results[0].metadata['search_query'] == 'vergi cezası nasıl iptal edilir'


@respx.mock
def test_danistay_document_is_extracted_from_the_escaped_page_shell():
    route = respx.get(f'{DanistayAdapter.BASE_URL}/getDokuman').mock(
        return_value=httpx.Response(200, text=_fixture('danistay_document.html')),
    )
    doc = DanistayAdapter().fetch_document('1206586500', metadata={'search_query': 'kira', 'court_chamber': 'VDDK'})

    assert route.calls.last.request.url.params['arananKelime'] == 'kira'
    assert doc.doc_type == 'decision'
    assert _looks_like_clean_text(doc.full_text)
    assert len(doc.full_text) > 500
    assert doc.court_chamber == 'VDDK'


@respx.mock
def test_danistay_document_without_the_embedded_fragment_is_skipped():
    respx.get(f'{DanistayAdapter.BASE_URL}/getDokuman').mock(
        return_value=httpx.Response(200, text='<html><body>Oturum zaman aşımı</body></html>'),
    )
    assert DanistayAdapter().fetch_document('1') is None


# --- mevzuat.gov.tr ----------------------------------------------------------

@respx.mock
def test_mevzuat_search_sends_the_query_base64_encoded_and_keeps_the_norm_type():
    route = respx.post(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatDatatable').mock(
        return_value=httpx.Response(200, text=_fixture('mevzuat_search.json')),
    )
    results = MevzuatAdapter().live_search('kira', {}, limit=2)

    assert json.loads(route.calls.last.request.content)['parameters']['AranacakIfade'] == 'a2lyYQ=='
    row = json.loads(_fixture('mevzuat_search.json'))['data'][0]
    first = results[0]
    assert first.external_id == f"{row['mevzuatTur']}.{row['mevzuatTertip']}.{row['mevzuatNo']}"
    assert first.title == row['mevAdi']
    assert first.metadata['norm_type'] == row['mevzuatTurEnumString']
    assert first.url == f"{MevzuatAdapter.BASE_URL}/{row['url']}"


@respx.mock
def test_mevzuat_document_text_has_no_markup_or_stylesheet_leak():
    route = respx.get(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatFihristDetayIframe').mock(
        return_value=httpx.Response(200, text=_fixture('mevzuat_document.html')),
    )
    doc = MevzuatAdapter().fetch_document('1.5.7578', metadata={'norm_type': 'Kanunlar'})

    params = route.calls.last.request.url.params
    assert (params['MevzuatTur'], params['MevzuatTertip'], params['MevzuatNo']) == ('1', '5', '7578')
    assert (doc.doc_type, doc.norm_type) == ('legislation', 'Kanunlar')
    assert _looks_like_clean_text(doc.full_text)
    assert 'font-family' not in doc.full_text and 'mso-' not in doc.full_text
    assert len(doc.full_text) > 500


def test_mevzuat_document_with_a_malformed_id_is_skipped():
    assert MevzuatAdapter().fetch_document('not-three-parts') is None


# --- Anayasa Mahkemesi -------------------------------------------------------

@respx.mock
def test_aym_search_ranks_the_recent_window_by_keyword():
    respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(
        return_value=httpx.Response(200, text=_fixture('aym_search.json')),
    )
    rows = json.loads(_fixture('aym_search.json'))['data']
    target = rows[0]
    # A real word from the first decision's summary; the longest one, so it is never a stopword.
    keyword = max(target['kararKonusu'].replace(',', ' ').split(), key=len)

    results = AymAdapter().live_search(keyword, {}, limit=5)

    assert target['id'] in [r.external_id for r in results]
    hit = next(r for r in results if r.external_id == target['id'])
    assert hit.metadata['summary'] == target['kararKonusu']
    assert hit.metadata['esas_no'] == target['basvuruNo']
    assert isinstance(hit.metadata['decision_date'], date)


@respx.mock
def test_aym_search_returns_nothing_when_no_decision_matches():
    respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(
        return_value=httpx.Response(200, text=_fixture('aym_search.json')),
    )
    assert AymAdapter().live_search('zzzyokboylebirkelime', {}) == []


def test_aym_search_with_only_stopwords_makes_no_request():
    assert AymAdapter().live_search('ve ile bir', {}) == []


@respx.mock
def test_aym_document_is_the_full_decision_fetched_by_id():
    route = respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(
        return_value=httpx.Response(200, text=_fixture('aym_decision.json')),
    )
    doc = AymAdapter().fetch_document('196144a2-f2fa-d629-953f-a7e5e4d2d240', metadata={'karar_tipi': 'BireyselBasvuru'})

    assert json.loads(route.calls.last.request.content) == {
        'id': '196144a2-f2fa-d629-953f-a7e5e4d2d240', 'size': 1, 'kararTipi': 'BireyselBasvuru'}
    assert doc.full_text.startswith('TÜRKİYE CUMHURİYETİ\n')
    assert 'ELANUR GEMİCİ' in doc.full_text and '<' not in doc.full_text and '\r' not in doc.full_text
    assert '\n\n\n' not in doc.full_text
    assert (doc.esas_no, doc.court_chamber, str(doc.decision_date)) == ('2018/23070', 'Birinci Bölüm', '2022-10-06')
    assert doc.title == 'AYM Birinci Bölüm — ELANUR GEMİCİ VE DİĞERLERİ (B.No: 2018/23070)'


@respx.mock
def test_aym_decision_without_text_is_none_and_a_failing_site_raises():
    respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(
        side_effect=[httpx.Response(200, json={'total': 1, 'data': [{'id': 'x', 'kararTipi': 'NormDenetimi', 'icerik': ''}]}),
                     httpx.Response(429)],
    )
    assert AymAdapter().fetch_document('x', metadata={'karar_tipi': 'NormDenetimi'}) is None
    with pytest.raises(RateLimited):
        AymAdapter().fetch_document('x', metadata={'karar_tipi': 'NormDenetimi'})


def test_word_settings_and_comments_are_not_text():
    raw = ('<!--[if gte mso 9]><xml><w:WordDocument><w:View>Print</w:View><w:Zoom>21</w:Zoom></w:WordDocument></xml>'
           '<![endif]--><xml>false false</xml><p>ANAYASA MAHKEMESİ KARARI</p>')
    assert _strip_html(raw) == 'ANAYASA MAHKEMESİ KARARI'


def test_aym_norm_review_decisions_get_a_readable_title():
    meta = AymAdapter._metadata({'id': 'n', 'kararTipi': 'NormDenetimi', 'esasNo': '2018/96', 'kararNo': '2023/222'})
    assert (meta['title'], meta['court_chamber'], meta['karar_no']) == (
        'AYM Norm Denetimi — E.2018/96 K.2023/222', 'Norm Denetimi', '2023/222')


@respx.mock
def test_aym_bulk_crawl_pages_the_archive_and_fetches_each_decision():
    listing = json.loads(_fixture('aym_search.json'))
    listing['total'] = len(listing['data'])  # a one-page archive

    def answer(request):
        body = json.loads(request.content)
        if 'id' not in body:
            return httpx.Response(200, json=listing)
        row = next(r for r in listing['data'] if r['id'] == body['id'])
        return httpx.Response(200, json={'total': 1, 'data': [{**row, 'icerik': f"<p>Karar metni {row['id']}</p>"}]})

    route = respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(side_effect=answer)
    docs = list(AymAdapter().bulk_crawl(None, max_pages=10, page_size=len(listing['data'])))

    expected = [row['id'] for row in listing['data'] if row.get('id') is not None and row.get('kararTipi')]
    assert [d.external_id for d in docs] == expected
    assert route.call_count == 1 + len(expected)   # one listing page, then one request per decision
    assert all(d.full_text == f'Karar metni {d.external_id}' and d.doc_type == 'decision' for d in docs)


# --- listing by unit (what the crawler drives) -------------------------------

@respx.mock
def test_yargitay_day_listing_uses_the_detailed_search_with_no_keyword():
    route = respx.post(f'{YargitayAdapter.BASE_URL}/aramadetaylist').mock(
        return_value=httpx.Response(200, text=_fixture('yargitay_day.json')),
    )
    listing = YargitayAdapter().list_page(CrawlUnit('day', '2024-03-04'), page=2, page_size=3)

    sent = json.loads(route.calls.last.request.content)['data']
    assert (sent['arananKelime'], sent['baslangicTarihi'], sent['bitisTarihi']) == ('', '04.03.2024', '04.03.2024')
    assert (sent['pageSize'], sent['pageNumber']) == (3, 3)   # pages are 0-based here, 1-based on the site

    recorded = json.loads(_fixture('yargitay_day.json'))['data']
    assert [stub.external_id for stub in listing.stubs] == [row['id'] for row in recorded['data']]
    assert all(stub.metadata['decision_date'] == date(2024, 3, 4) for stub in listing.stubs)
    assert listing.has_more == ((2 + 1) * 3 < recorded['recordsTotal'])


@respx.mock
def test_keyword_listing_reports_more_pages_from_the_sites_total():
    respx.post(f'{YargitayAdapter.BASE_URL}/aramalist').mock(
        return_value=httpx.Response(200, text=_fixture('yargitay_search.json')),
    )
    listing = YargitayAdapter().list_page(CrawlUnit('keyword', 'kira'), page=0, page_size=2)
    assert len(listing.stubs) == 2 and listing.has_more is True
    assert listing.stubs[0].metadata['search_query'] == 'kira'


@respx.mock
def test_an_empty_page_ends_the_unit():
    respx.post(f'{YargitayAdapter.BASE_URL}/aramadetaylist').mock(
        return_value=httpx.Response(200, json={'data': {'data': [], 'recordsTotal': 1859}}),
    )
    listing = YargitayAdapter().list_page(CrawlUnit('day', '2024-03-04'), page=50, page_size=100)
    assert listing.stubs == [] and listing.has_more is False


@respx.mock
def test_emsal_day_listing_keeps_the_full_court_name_and_finality():
    route = respx.post(f'{EmsalAdapter.BASE_URL}/aramadetaylist').mock(
        return_value=httpx.Response(200, text=_fixture('emsal_day.json')),
    )
    listing = EmsalAdapter().list_page(CrawlUnit('day', '2024-03-04'), page=0, page_size=3)

    assert json.loads(route.calls.last.request.content)['data']['baslangicTarihi'] == '04.03.2024'
    row = json.loads(_fixture('emsal_day.json'))['data']['data'][0]
    stub = listing.stubs[0]
    assert stub.metadata['court_chamber'] == row['daire']
    assert 'Bölge Adliye Mahkemesi' in stub.metadata['court_chamber']
    assert stub.metadata['finality'] == row['durum']
    assert stub.title.startswith(row['daire'])        # no "Yargıtay" prefix on a BAM decision
    assert stub.url.startswith('https://emsal.uyap.gov.tr/getDokuman')


@respx.mock
def test_emsal_document_becomes_clean_text_and_carries_finality():
    respx.get(f'{EmsalAdapter.BASE_URL}/getDokuman').mock(
        return_value=httpx.Response(200, text=_fixture('emsal_document.json')),
    )
    meta = {'court_chamber': 'Antalya Bölge Adliye Mahkemesi 4. Hukuk Dairesi', 'esas_no': '2024/806',
            'karar_no': '2024/325', 'finality': 'KESİNLEŞTİ'}
    doc = EmsalAdapter().fetch_document('1002512100', metadata=meta)

    assert _looks_like_clean_text(doc.full_text) and len(doc.full_text) > 300
    assert doc.finality == 'KESİNLEŞTİ'
    assert doc.title == 'Antalya Bölge Adliye Mahkemesi 4. Hukuk Dairesi E.2024/806 K.2024/325'


@respx.mock
def test_danistay_day_listing():
    route = respx.post(f'{DanistayAdapter.BASE_URL}/aramadetaylist').mock(
        return_value=httpx.Response(200, text=_fixture('danistay_search.json')),
    )
    listing = DanistayAdapter().list_page(CrawlUnit('day', '2024-03-04'), page=0, page_size=2)

    sent = json.loads(route.calls.last.request.content)['data']
    assert (sent['andKelimeler'], sent['orKelimeler'], sent['baslangicTarihi']) == ([], [], '04.03.2024')
    row = json.loads(_fixture('danistay_search.json'))['data']['data'][0]
    assert listing.stubs[0].metadata['court_chamber'] == row['daireKurul']
    assert listing.stubs[0].title.startswith('Danıştay ')


@respx.mock
def test_mevzuat_lists_a_whole_legislation_type_without_a_search_phrase():
    route = respx.post(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatDatatable').mock(
        return_value=httpx.Response(200, text=_fixture('mevzuat_norm_type.json')),
    )
    listing = MevzuatAdapter().list_page(CrawlUnit('norm_type', '2'), page=1, page_size=3)

    sent = json.loads(route.calls.last.request.content)
    assert (sent['parameters'], sent['start'], sent['length']) == ({'MevzuatTur': 2}, 3, 3)
    recorded = json.loads(_fixture('mevzuat_norm_type.json'))
    assert listing.stubs[0].title == recorded['data'][0]['mevAdi']
    assert listing.stubs[0].metadata['norm_type'] == recorded['data'][0]['mevzuatTurEnumString']
    assert listing.has_more == ((1 + 1) * 3 < recorded['recordsTotal'])


@respx.mock
def test_aym_listing_rows_are_decisions_to_fetch():
    respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(
        return_value=httpx.Response(200, text=_fixture('aym_search.json')),
    )
    listing = AymAdapter().list_page(CrawlUnit('all'), page=0, page_size=5)
    stub = listing.stubs[0]
    assert stub.document is None                        # the summary is not the decision
    assert stub.metadata['karar_tipi'] and stub.metadata['title'] == stub.title
    assert listing.has_more is True


@pytest.mark.parametrize('adapter_cls,unit', [
    (YargitayAdapter, CrawlUnit('all')),
    (DanistayAdapter, CrawlUnit('norm_type', '1')),
    (MevzuatAdapter, CrawlUnit('day', '2024-03-04')),
    (AymAdapter, CrawlUnit('keyword', 'kira')),
])
def test_listing_a_unit_kind_the_source_lacks_is_an_error(adapter_cls, unit):
    assert unit.kind not in adapter_cls.crawl_unit_kinds
    with pytest.raises(ValueError):
        adapter_cls().list_page(unit, 0, 10)


@respx.mock
@pytest.mark.parametrize('response', [
    httpx.Response(503),
    httpx.Response(200, text='<html>Bakım çalışması</html>'),
    httpx.Response(200, json=['not', 'an', 'object']),
])
def test_a_failed_listing_raises_instead_of_looking_empty(response):
    respx.route().mock(return_value=response)
    with pytest.raises(SourceUnavailable):
        YargitayAdapter().list_page(CrawlUnit('day', '2024-03-04'), 0, 10)


@respx.mock
def test_a_listing_network_error_raises_source_unavailable():
    respx.route().mock(side_effect=httpx.ConnectTimeout('timed out'))
    with pytest.raises(SourceUnavailable):
        MevzuatAdapter().list_page(CrawlUnit('norm_type', '1'), 0, 10)


# --- failures ----------------------------------------------------------------

@respx.mock
@pytest.mark.parametrize('adapter_cls', list(ADAPTER_REGISTRY.values()), ids=list(ADAPTER_REGISTRY))
def test_search_degrades_to_no_results_when_the_site_fails(adapter_cls):
    respx.route().mock(return_value=httpx.Response(503))
    assert adapter_cls().live_search('kira sözleşmesi', {}) == []


@respx.mock
@pytest.mark.parametrize('adapter_cls', list(ADAPTER_REGISTRY.values()), ids=list(ADAPTER_REGISTRY))
def test_search_degrades_to_no_results_on_a_network_error(adapter_cls):
    respx.route().mock(side_effect=httpx.ConnectTimeout('timed out'))
    assert adapter_cls().live_search('kira sözleşmesi', {}) == []


@respx.mock
@pytest.mark.parametrize('adapter_cls', [YargitayAdapter, DanistayAdapter, MevzuatAdapter])
def test_a_document_that_is_not_there_is_none(adapter_cls):
    respx.route().mock(return_value=httpx.Response(404))
    assert adapter_cls().fetch_document('1.2.3') is None


@respx.mock
@pytest.mark.parametrize('adapter_cls', [YargitayAdapter, DanistayAdapter, MevzuatAdapter])
@pytest.mark.parametrize('failure,expected', [
    (httpx.Response(500), SourceUnavailable),
    (httpx.ConnectTimeout('timed out'), SourceUnavailable),
    (httpx.Response(429, headers={'Retry-After': '120'}), RateLimited),
])
def test_a_site_that_fails_says_so_instead_of_looking_like_a_missing_document(adapter_cls, failure, expected):
    """So the crawler stops and retries, rather than writing the document off."""
    if isinstance(failure, Exception):
        respx.route().mock(side_effect=failure)
    else:
        respx.route().mock(return_value=failure)
    with pytest.raises(expected) as raised:
        adapter_cls().fetch_document('1.2.3')
    if expected is RateLimited:
        assert raised.value.retry_after == 120


def test_the_ministry_sites_share_one_pace_group():
    assert YargitayAdapter.pace_group == DanistayAdapter.pace_group == EmsalAdapter.pace_group == 'adalet-karararama'
    assert MevzuatAdapter.pace_group is None and AymAdapter.pace_group is None


# --- live checks (pytest -m live) --------------------------------------------

@pytest.mark.live
@pytest.mark.parametrize('adapter_cls,query', [
    (YargitayAdapter, 'kira'),
    (DanistayAdapter, 'vergi'),
    (MevzuatAdapter, 'kira'),
    (EmsalAdapter, 'kira'),
    (AymAdapter, 'başvuru'),
])
def test_live_site_still_answers_in_the_expected_format(adapter_cls, query):
    adapter = adapter_cls()
    results = adapter.live_search(query, {}, limit=3)
    assert results, f'{adapter_cls.__name__} returned nothing for a common term — format may have changed'
    doc = adapter.fetch_document(results[0].external_id, metadata=results[0].metadata)
    assert doc is not None and _looks_like_clean_text(doc.full_text)


@pytest.mark.live
@pytest.mark.parametrize('adapter_cls', [YargitayAdapter, DanistayAdapter, EmsalAdapter])
def test_live_site_still_lists_a_day_without_a_keyword(adapter_cls):
    """The whole date-range crawl rests on this endpoint accepting no search term."""
    listing = adapter_cls().list_page(CrawlUnit('day', '2024-03-04'), 0, 5)
    assert listing.stubs, f'{adapter_cls.__name__}: no decisions listed for a known working day'
    assert all(stub.metadata['decision_date'] == date(2024, 3, 4) for stub in listing.stubs)


@pytest.mark.live
def test_live_mevzuat_still_lists_a_type_without_a_phrase():
    listing = MevzuatAdapter().list_page(CrawlUnit('norm_type', '1'), 0, 5)
    assert len(listing.stubs) == 5 and listing.has_more


@respx.mock
def test_aym_summaries_are_stored_as_text_not_html():
    respx.post(f'{AymAdapter.BASE_URL}/core/public/search').mock(return_value=httpx.Response(200, json={
        'total': 1, 'data': [{'id': 7, 'kararKonusu': '<p>Başvuru, m&uuml;lkiyet hakkının ihlali iddiasına ilişkindir.</p>',
                              'kararTipi': 'BireyselBasvuru', 'basvuruNo': '2022/1', 'kararVerenBirimLabel': 'Birinci Bölüm'}],
    }))
    stub = AymAdapter().list_page(CrawlUnit('all'), 0, 10).stubs[0]
    assert stub.metadata['summary'] == 'Başvuru, mülkiyet hakkının ihlali iddiasına ilişkindir.'


def test_word_html_keeps_paragraphs_and_joins_wrapped_lines():
    from apps.search.adapters import _word_html_to_text

    raw = '<p class=MsoNormal>Başvuru, yaşam\r\r\nhakkının ihlali</p>\r\n<p>&nbsp;</p><p>HÜKÜM</p><table><tr><td>A</td></tr></table>'
    assert _word_html_to_text(raw) == 'Başvuru, yaşam hakkının ihlali\n\nHÜKÜM\nA'


@respx.mock
@pytest.mark.parametrize('adapter_cls', [YargitayAdapter, EmsalAdapter, DanistayAdapter])
def test_a_week_is_asked_for_as_one_date_span(adapter_cls):
    route = respx.post(f'{adapter_cls.BASE_URL}/aramadetaylist').mock(
        return_value=httpx.Response(200, json={'data': {'data': [], 'recordsTotal': 0}}))
    adapter_cls().list_page(CrawlUnit('day', '2024-03-04..2024-03-10'), 0, 100)
    body = json.loads(route.calls.last.request.content)['data']
    assert (body['baslangicTarihi'], body['bitisTarihi']) == ('04.03.2024', '10.03.2024')
