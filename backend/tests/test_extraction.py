"""Rule-based reading of documents (apps.documents.extraction) and what
happens when a document is stored (apps.documents.indexing). The texts are
shaped on real ones from UYAP Emsal, Danıştay, AYM and mevzuat.gov.tr."""

import datetime

import pytest

from apps.documents import extraction as x
from apps.documents.indexing import index_document
from apps.documents.models import CitationLink, Document

from .factories import DocumentFactory, SourceFactory

pytestmark = pytest.mark.django_db

EMSAL = '''T.C.
İSTANBUL
5. ASLİYE TİCARET MAHKEMESİ

ESAS NO : 2026/1541 Esas
KARAR NO : 2026/870

DAVA : Tazminat (Trafik Sigorta Sözleşmesi Kaynaklı Rücuen)
DAVA TARİHİ : 17/12/2025
KARAR TARİHİ : 09/10/2026

Mahkememizde görülmekte olan davanın yapılan açık yargılaması sonunda,
GEREĞİ DÜŞÜNÜLDÜ:
Davacı vekili 6098 sayılı Türk Borçlar Kanunu ve 2918 sayılı Karayolları Trafik Kanunu uyarınca rücu istemiştir.
TBK m. 49 ve HMK'nın 297. maddesi gereğince değerlendirilmiş; Yargıtay 17. HD'nin 2019/4455 E., 2020/123 K. sayılı kararı da bu yöndedir.
HÜKÜM: Gerekçesi yukarıda açıklandığı üzere;
Davanın KISMEN KABULÜNE, fazlaya ilişkin talebin REDDİNE,
Bölge Adliye Mahkemesi nezdinde İstinaf yolu açık olmak üzere verilen karar açıkça okunup usulen anlatıldı. 09/10/2026
'''


# --- reading decisions -----------------------------------------------------------

def test_a_decision_heading_is_read():
    facts = x.extract_decision(EMSAL)
    assert facts['esas_no'] == '2026/1541' and facts['karar_no'] == '2026/870'
    assert (facts['decision_date'], facts['filing_date']) == ('2026-10-09', '2025-12-17')
    assert facts['case_type'] == 'Tazminat (Trafik Sigorta Sözleşmesi Kaynaklı Rücuen)'
    assert facts['court'] == 'İSTANBUL 5. ASLİYE TİCARET MAHKEMESİ'
    assert facts['remedy'] == 'istinaf yolu açık'


def test_the_outcome_is_read_from_the_ruling_most_specific_first():
    assert x.extract_decision(EMSAL)['outcome'] == 'kısmen kabul'
    assert x.extract_decision('HÜKÜM: İlk derece mahkemesi kararının BOZULMASINA')['outcome'] == 'bozma'
    # What a lower court did, told before the ruling, is not this decision's outcome.
    text = 'İlk derece mahkemesince davanın kabulüne karar verilmiştir.\nHÜKÜM: İstinaf başvurusunun esastan REDDİNE'
    assert x.extract_decision(text)['outcome'] == 'ret'


def test_citations_are_read():
    facts = x.extract_decision(EMSAL)
    assert facts['cited_laws'] == [
        {'number': '6098', 'name': 'Türk Borçlar Kanunu'}, {'number': '2918', 'name': 'Karayolları Trafik Kanunu'}]
    assert facts['cited_articles'] == ['TBK m. 49', 'HMK m. 297']
    assert facts['cited_decisions'] == [{'esas_no': '2019/4455', 'karar_no': '2020/123'}]


@pytest.mark.parametrize('heading,esas,karar', [
    ('Esas-Karar No: 2026/850 Esas - 2026/633\nESAS NO : 2026/850\nKARAR NO : 2026/633', '2026/850', '2026/633'),
    ('DOSYA NO : 2025/927\nKARAR NO : 2026/903', '2025/927', '2026/903'),
    ('DANIŞTAY 2025/734 E. , 2026/193 K.', '2025/734', '2026/193'),
    ('(Başvuru Numarası: 2018/23070)\nKarar Tarihi: 6/10/2022', '2018/23070', None),
    ('Esas No : 2025/ 0734', '2025/734', None),
])
def test_number_formats(heading, esas, karar):
    facts = x.extract_decision(heading)
    assert facts.get('esas_no') == esas and facts.get('karar_no') == karar


def test_dates_as_one_court_system_prints_them():
    facts = x.extract_decision('DAVA TARİHİ : Tue Oct 14 00:00:00 TRT 2025\nKARAR TARİHİ : 12/10/2026')
    assert (facts['filing_date'], facts['decision_date']) == ('2025-10-14', '2026-10-12')


def test_spaced_out_court_names_are_joined():
    facts = x.extract_decision('"İçtihat Metni" T.C.\n D A N I Ş T A Y\nVERGİ DAVA DAİRELERİ KURULU\nEsas No : 2025/734')
    assert facts['court'] == 'DANIŞTAY VERGİ DAVA DAİRELERİ KURULU'


def test_nothing_is_guessed():
    assert x.extract_decision('Bu metinde künye yok.') == {}


# --- reading laws ----------------------------------------------------------------

LAW = '''TAPU KANUNU İLE BAZI KANUNLARDA DEĞİŞİKLİK YAPILMASINA DAİR KANUN

Kanun Numarası : 7579
Kabul Tarihi : 3/7/2026
Yayımlandığı Resmî Gazete : Tarih : 10/7/2026 Sayı : 33012

MADDE 1- (1) 22/12/1934 tarihli ve 2644 sayılı Tapu Kanununun 35 inci maddesi değiştirilmiştir.
MADDE 2- (1) Aynı Kanuna ek madde eklenmiştir.
GEÇİCİ MADDE 1- (1) Bu Kanunun yürürlüğe girdiği tarihte görülmekte olan işler eski hükümlere tabidir.
MADDE 3- (1) Bu Kanun yayımı tarihinde yürürlüğe girer.
'''


def test_a_laws_heading_is_read_and_its_articles_split():
    assert x.extract_legislation(LAW) == {
        'law_number': '7579', 'adopted_on': '2026-07-03', 'gazette_date': '2026-07-10', 'gazette_number': '33012'}
    articles = x.split_articles(LAW)
    assert [number for number, _ in articles] == ['1', '2', 'Geçici 1', '3']
    assert articles[0][1].startswith('MADDE 1- (1) 22/12/1934')


# --- what is not a document --------------------------------------------------------

@pytest.mark.parametrize('text,reason', [
    ('Kısa.', 'çok kısa'),
    ('<html><body>Oturum zaman aşımına uğradı. Lütfen yeniden giriş yapın.</body></html>' + ' x' * 200, 'hata sayfası'),
    ('<div class="x">' + 'Karar metni ' * 40 + '</div>', 'HTML'),
    ('lorem ipsum dolor sit amet ' * 20, 'ifadesi yok'),
])
def test_what_is_not_a_document_is_refused_with_a_reason(text, reason):
    assert reason in x.rejection_reason(text, 'decision')


def test_a_real_decision_is_accepted():
    assert x.rejection_reason(EMSAL, 'decision') == ''


def test_text_is_cleaned():
    assert x.clean_text('Satır bir  \r\n\r\n\r\n\r\n  Satır iki\r') == 'Satır bir\n\nSatır iki'


# --- storing ---------------------------------------------------------------------

def test_storing_a_decision_records_its_facts():
    doc = index_document(DocumentFactory(esas_no='2026/1541', karar_no='2026/870',
                                         decision_date=datetime.date(2026, 10, 9), full_text=EMSAL))
    doc.refresh_from_db()
    assert doc.facts['case_type'].startswith('Tazminat') and doc.facts['outcome'] == 'kısmen kabul'
    assert doc.quality_issues == []


def test_when_text_and_listing_disagree_the_text_wins_and_it_is_recorded():
    """UYAP Emsal served E.2025/927 K.2026/903 under a listing row for
    E.2026/89 K.2026/902 (seen 2026-10-14)."""
    text = EMSAL.replace('ESAS NO : 2026/1541 Esas', 'DOSYA NO : 2025/927').replace('KARAR NO : 2026/870', 'KARAR NO : 2026/903')
    doc = index_document(DocumentFactory(
        title='İstanbul 5. Asliye Ticaret Mahkemesi E.2026/89 K.2026/902',
        esas_no='2026/89', karar_no='2026/902', decision_date=datetime.date(2026, 10, 9), full_text=text,
    ))
    doc.refresh_from_db()
    assert (doc.esas_no, doc.karar_no) == ('2025/927', '2026/903')
    assert doc.title == 'İstanbul 5. Asliye Ticaret Mahkemesi E.2025/927 K.2026/903'
    assert doc.facts['listing'] == {'esas_no': '2026/89', 'karar_no': '2026/902', 'decision_date': '2026-10-09'}
    assert doc.quality_issues == ['listing_esas_no', 'listing_karar_no']


def test_missing_listing_fields_are_filled_from_the_text():
    doc = index_document(DocumentFactory(esas_no='', karar_no='', decision_date=None, full_text=EMSAL))
    assert (doc.esas_no, doc.karar_no, str(doc.decision_date)) == ('2026/1541', '2026/870', '2026-10-09')


def test_a_decision_with_no_date_anywhere_is_flagged():
    doc = index_document(DocumentFactory(decision_date=None, esas_no='2026/1', full_text='Davanın REDDİNE. ' * 30))
    assert 'no_date' in doc.quality_issues


def test_storing_a_law_splits_it_into_articles_and_decisions_link_to_it():
    source = SourceFactory(key='tr-mevzuat', name='Mevzuat')
    law = index_document(DocumentFactory(source=source, doc_type='legislation', title='Tapu Kanunu', full_text=LAW))
    assert [a.article_no for a in law.articles.order_by('article_no')] == ['1', '2', '3', 'Geçici 1']
    cited = DocumentFactory(esas_no='2019/4455', karar_no='2020/123', full_text='önceki karar ' * 40)

    decision = index_document(DocumentFactory(full_text=EMSAL.replace('2918 sayılı', '7579 sayılı')))

    links = {link.to_document_id: link.citation_text for link in CitationLink.objects.filter(from_document=decision)}
    assert links[cited.id] == 'E.2019/4455 K.2020/123'
    assert links[law.id] == '7579 sayılı Karayolları Trafik Kanunu'


def test_indexing_twice_gives_the_same_result():
    doc = DocumentFactory(full_text=EMSAL)
    index_document(doc)
    first = (dict(doc.facts), list(doc.quality_issues), doc.citations_out.count())
    index_document(Document.objects.get(id=doc.id))
    doc.refresh_from_db()
    assert (doc.facts, doc.quality_issues, doc.citations_out.count()) == first


def test_source_facts_are_kept():
    doc = index_document(DocumentFactory(full_text=EMSAL), source_facts={'outcome': 'Esas (İhlal)', 'gazette_number': ''})
    assert doc.facts['source'] == {'outcome': 'Esas (İhlal)'}


APPEAL = """T.C.
ADANA BÖLGE ADLİYE MAHKEMESİ
17. HUKUK DAİRESİ
DOSYA NO : 2026/1566
KARAR NO : 2026/1707
İNCELENEN KARARIN MAHKEMESİ : ADANA 3. ASLİYE TİCARET MAHKEMESİ
KARAR TARİHİ : 22/05/2026
NUMARASI : 2026/495 Esas 2026/335 Karar
DAVACI : ...
KARAR TARİHİ : 02/10/2026
Davanın REDDİNE dair verilen karara karşı istinaf başvurusunun esastan REDDİNE, kesin olmak üzere karar verildi.
""" + 'Gerekçe metni. ' * 40


def test_an_appeal_decision_is_read_without_the_decision_under_review():
    facts = x.extract_decision(APPEAL)
    assert (facts['esas_no'], facts['karar_no'], facts['decision_date']) == ('2026/1566', '2026/1707', '2026-10-02')


def test_a_listing_value_found_elsewhere_in_the_heading_is_not_a_disagreement():
    facts = {'decision_date': '2026-05-22', 'esas_no': '2026/1566'}
    assert x.compare_with_listing(facts, esas_no='2026/1566', karar_no='', decision_date='2026-10-02', text=APPEAL) == []
    assert x.compare_with_listing(facts, esas_no='2026/9999', karar_no='', decision_date='2026-10-02', text=APPEAL) == ['esas_no']


def test_a_reindex_undoes_a_correction_that_was_a_misreading():
    """Indexed once with the old reading (the reviewed decision's date taken
    as the court's), then re-indexed: the listing's date comes back."""
    doc = DocumentFactory(decision_date=datetime.date(2026, 5, 22), esas_no='2026/1566', karar_no='2026/1707',
                          full_text=APPEAL)
    doc.facts = {'listing': {'esas_no': '2026/1566', 'karar_no': '2026/1707', 'decision_date': '2026-10-02'}}
    doc.quality_issues = ['listing_decision_date']
    doc.save()

    index_document(Document.objects.get(id=doc.id))

    doc.refresh_from_db()
    assert str(doc.decision_date) == '2026-10-02' and doc.quality_issues == []
