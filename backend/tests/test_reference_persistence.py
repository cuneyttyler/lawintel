import pytest

from apps.documents.models import CitationLink, Document
from apps.documents.views import _persist_document_references

from .factories import DocumentFactory

pytestmark = pytest.mark.django_db


def test_decision_matched_by_esas_and_karar_number_not_title():
    main = DocumentFactory()
    existing = DocumentFactory(
        title='Tamamen farklı başlık', esas_no='2019/123', karar_no='2020/456', court_chamber='Yargıtay 9. Hukuk Dairesi',
    )
    before = Document.objects.count()
    out = _persist_document_references(main, [{
        'text': 'Yargıtay 9. HD E. 2019/123, K. 2020/456', 'type': 'decision', 'query': 'yargıtay 9 hd 2019/123',
        'court': '', 'esas_no': '2019 / 123', 'karar_no': '2020/456',
    }])
    assert Document.objects.count() == before
    assert out[0]['document_id'] == str(existing.id)
    assert CitationLink.objects.filter(from_document=main, to_document=existing).exists()


def test_numbers_are_read_from_the_reference_text_when_fields_are_empty():
    main = DocumentFactory()
    existing = DocumentFactory(esas_no='2018/77', karar_no='2019/88')
    out = _persist_document_references(main, [{
        'text': 'E. 2018/77, K. 2019/88 sayılı karar', 'type': 'decision', 'query': 'x',
    }])
    assert out[0]['document_id'] == str(existing.id)


def test_unknown_reference_creates_a_document_with_its_numbers_and_links_it_once():
    main = DocumentFactory()
    ref = {'text': 'E. 2001/5, K. 2002/6', 'type': 'decision', 'query': 'bilinmeyen karar', 'court': 'Danıştay 3. Daire'}
    first = _persist_document_references(main, [ref])
    second = _persist_document_references(main, [ref])
    created = Document.objects.get(pk=first[0]['document_id'])
    assert (created.esas_no, created.karar_no, created.court_chamber) == ('2001/5', '2002/6', 'Danıştay 3. Daire')
    assert second[0]['document_id'] == first[0]['document_id']
    assert CitationLink.objects.filter(from_document=main, to_document=created).count() == 1


def test_a_lone_number_that_matches_several_documents_is_not_guessed():
    main = DocumentFactory()
    DocumentFactory(esas_no='2015/9', karar_no='2016/1')
    DocumentFactory(esas_no='2015/9', karar_no='2016/2')
    out = _persist_document_references(main, [{'text': 'E. 2015/9', 'type': 'decision', 'query': 'esas 2015/9'}])
    created = Document.objects.get(pk=out[0]['document_id'])
    assert created.esas_no == '2015/9' and created.karar_no == ''
