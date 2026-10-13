from datetime import date

import pytest

from apps.practice.models import Deadline, LibraryItem, Matter, MatterLink

from .factories import (
    DeadlineFactory,
    DeadlineRuleFactory,
    DocumentFactory,
    FolderFactory,
    LibraryItemFactory,
    MatterFactory,
    PetitionTemplateFactory,
)

pytestmark = pytest.mark.django_db

P = '/api/v1/practice'


# --- matters -----------------------------------------------------------------

def test_create_matter_sets_owner_and_default_stage(auth_client, user):
    response = auth_client.post(f'{P}/matters/', {'title': 'Kira davası', 'client_name': 'A. Yılmaz'}, format='json')

    assert response.status_code == 201
    matter = Matter.objects.get()
    assert matter.owner == user
    assert matter.stage == 'on_inceleme'
    assert matter.client_name == 'A. Yılmaz'


def test_create_matter_requires_a_title(auth_client):
    response = auth_client.post(f'{P}/matters/', {'client_name': 'A. Yılmaz'}, format='json')
    assert response.status_code == 400
    assert 'title' in response.json()


def test_move_matter_to_another_stage(auth_client, user):
    matter = MatterFactory(owner=user)
    response = auth_client.patch(f'{P}/matters/{matter.id}/', {'stage': 'karar'}, format='json')
    assert response.status_code == 200
    matter.refresh_from_db()
    assert matter.stage == 'karar'


def test_matter_rejects_an_unknown_stage(auth_client, user):
    matter = MatterFactory(owner=user)
    response = auth_client.patch(f'{P}/matters/{matter.id}/', {'stage': 'bilinmeyen'}, format='json')
    assert response.status_code == 400


def test_update_matter_notes(auth_client, user):
    matter = MatterFactory(owner=user)
    auth_client.patch(f'{P}/matters/{matter.id}/', {'notes': 'Tanık listesi eksik.'}, format='json')
    matter.refresh_from_db()
    assert matter.notes == 'Tanık listesi eksik.'


def test_matter_detail_includes_linked_documents(auth_client, user):
    matter = MatterFactory(owner=user)
    document = DocumentFactory(title='Emsal karar')
    MatterLink.objects.create(matter=matter, document=document)

    body = auth_client.get(f'{P}/matters/{matter.id}/').json()

    assert [link['document_detail']['title'] for link in body['links']] == ['Emsal karar']


def test_link_a_document_to_own_matter(auth_client, user):
    matter = MatterFactory(owner=user)
    document = DocumentFactory()
    response = auth_client.post(
        f'{P}/matter-links/', {'matter': str(matter.id), 'document': str(document.id)}, format='json',
    )
    assert response.status_code == 201
    assert matter.links.get().document == document


def test_delete_matter(auth_client, user):
    matter = MatterFactory(owner=user)
    assert auth_client.delete(f'{P}/matters/{matter.id}/').status_code == 204
    assert not Matter.objects.exists()


# --- library -----------------------------------------------------------------

def test_create_folder_and_report_item_count(auth_client, user):
    response = auth_client.post(f'{P}/folders/', {'name': 'Kira'}, format='json')
    assert response.status_code == 201
    folder_id = response.json()['id']
    LibraryItemFactory(owner=user, folder_id=folder_id)

    rows = auth_client.get(f'{P}/folders/').json()
    rows = rows['results'] if isinstance(rows, dict) else rows
    assert [(row['name'], row['item_count']) for row in rows] == [('Kira', 1)]


def test_save_document_to_library(auth_client, user):
    document = DocumentFactory()
    response = auth_client.post(f'{P}/library-items/', {'document': str(document.id)}, format='json')
    assert response.status_code == 201
    item = LibraryItem.objects.get()
    assert (item.owner, item.document, item.folder) == (user, document, None)


def test_saving_the_same_document_twice_returns_the_existing_item(auth_client):
    document = DocumentFactory()
    first = auth_client.post(f'{P}/library-items/', {'document': str(document.id)}, format='json')
    second = auth_client.post(f'{P}/library-items/', {'document': str(document.id)}, format='json')

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()['id'] == first.json()['id']
    assert LibraryItem.objects.count() == 1


def test_two_users_can_each_save_the_same_document(auth_client, other_user):
    document = DocumentFactory()
    LibraryItemFactory(owner=other_user, document=document)
    response = auth_client.post(f'{P}/library-items/', {'document': str(document.id)}, format='json')
    assert response.status_code == 201
    assert LibraryItem.objects.count() == 2


def test_save_to_library_with_folder_note_and_tags(auth_client, user):
    folder = FolderFactory(owner=user)
    response = auth_client.post(f'{P}/library-items/', {
        'document': str(DocumentFactory().id), 'folder': str(folder.id),
        'note': 'Tahliye için önemli', 'tags': ['kira', 'tahliye'],
    }, format='json')
    assert response.status_code == 201
    item = LibraryItem.objects.get()
    assert (item.folder, item.note, item.tags) == (folder, 'Tahliye için önemli', ['kira', 'tahliye'])


def test_save_to_library_rejects_an_unknown_document(auth_client):
    response = auth_client.post(
        f'{P}/library-items/', {'document': '00000000-0000-0000-0000-000000000000'}, format='json',
    )
    assert response.status_code == 400


def test_library_list_filters_by_folder(auth_client, user):
    folder = FolderFactory(owner=user)
    filed = LibraryItemFactory(owner=user, folder=folder)
    LibraryItemFactory(owner=user)

    everything = auth_client.get(f'{P}/library-items/').json()
    in_folder = auth_client.get(f'{P}/library-items/', {'folder': str(folder.id)}).json()

    assert everything['count'] == 2
    assert [row['id'] for row in in_folder['results']] == [str(filed.id)]


def test_remove_from_library(auth_client, user):
    item = LibraryItemFactory(owner=user)
    assert auth_client.delete(f'{P}/library-items/{item.id}/').status_code == 204
    assert not LibraryItem.objects.exists()


# --- deadlines ---------------------------------------------------------------

def test_create_manual_deadline(auth_client, user):
    matter = MatterFactory(owner=user)
    response = auth_client.post(
        f'{P}/deadlines/', {'title': 'Bilirkişi raporu', 'due_date': '2026-11-20', 'matter': str(matter.id)},
        format='json',
    )
    assert response.status_code == 201
    deadline = Deadline.objects.get()
    assert (deadline.owner, deadline.matter, deadline.source, deadline.status) == (user, matter, 'manual', 'pending')


def test_client_cannot_claim_a_deadline_came_from_uyap(auth_client):
    auth_client.post(f'{P}/deadlines/', {'title': 'x', 'due_date': '2026-11-20', 'source': 'auto'}, format='json')
    assert Deadline.objects.get().source == 'manual'


@pytest.mark.parametrize('payload', [
    {'due_date': '2026-11-20'},
    {'title': 'x'},
    {'title': 'x', 'due_date': '20.11.2026'},
])
def test_manual_deadline_validation(auth_client, payload):
    assert auth_client.post(f'{P}/deadlines/', payload, format='json').status_code == 400


def test_deadline_from_rule_adds_the_rule_offset(auth_client, user):
    DeadlineRuleFactory(key='istinaf_suresi_hmk', name='İstinaf Başvuru Süresi', offset_days=14)
    response = auth_client.post(
        f'{P}/deadlines/from-rule/', {'rule_key': 'istinaf_suresi_hmk', 'base_date': '2026-03-02'}, format='json',
    )

    assert response.status_code == 201
    deadline = Deadline.objects.get()
    assert deadline.due_date == date(2026, 3, 16)
    assert deadline.source == 'rule'
    assert deadline.title == 'İstinaf Başvuru Süresi'
    assert deadline.reminder_offsets == [30, 7, 1]
    assert deadline.matter is None
    assert response.json()['rule_detail']['offset_days'] == 14


def test_deadline_from_rule_crosses_month_and_year_ends(auth_client):
    DeadlineRuleFactory(key='itiraz_suresi_icra', offset_days=7)
    auth_client.post(
        f'{P}/deadlines/from-rule/', {'rule_key': 'itiraz_suresi_icra', 'base_date': '2026-12-28'}, format='json',
    )
    assert Deadline.objects.get().due_date == date(2027, 1, 4)


def test_deadline_from_rule_accepts_a_matter_and_custom_title(auth_client, user):
    DeadlineRuleFactory()
    matter = MatterFactory(owner=user)
    auth_client.post(f'{P}/deadlines/from-rule/', {
        'rule_key': 'istinaf_suresi_hmk', 'base_date': '2026-03-02', 'matter': str(matter.id), 'title': 'İstinaf',
    }, format='json')
    deadline = Deadline.objects.get()
    assert (deadline.matter, deadline.title) == (matter, 'İstinaf')


@pytest.mark.parametrize('payload,status', [
    ({'base_date': '2026-03-02'}, 400),
    ({'rule_key': 'istinaf_suresi_hmk'}, 400),
    ({'rule_key': 'istinaf_suresi_hmk', 'base_date': '02.03.2026'}, 400),
    ({'rule_key': 'olmayan_kural', 'base_date': '2026-03-02'}, 404),
    ({'rule_key': 'istinaf_suresi_hmk', 'base_date': '2026-03-02', 'matter': 'not-a-uuid'}, 400),
    ({'rule_key': 'istinaf_suresi_hmk', 'base_date': '2026-03-02',
      'matter': '00000000-0000-0000-0000-000000000000'}, 400),
])
def test_deadline_from_rule_validation(auth_client, payload, status):
    DeadlineRuleFactory()
    assert auth_client.post(f'{P}/deadlines/from-rule/', payload, format='json').status_code == status
    assert not Deadline.objects.exists()


def test_deadline_from_rule_rejects_another_users_matter(auth_client, other_user):
    DeadlineRuleFactory()
    matter = MatterFactory(owner=other_user)
    response = auth_client.post(f'{P}/deadlines/from-rule/', {
        'rule_key': 'istinaf_suresi_hmk', 'base_date': '2026-03-02', 'matter': str(matter.id),
    }, format='json')
    assert response.status_code == 400
    assert not Deadline.objects.exists()


@pytest.mark.parametrize('status', ['done', 'dismissed'])
def test_mark_deadline_status(auth_client, user, status):
    deadline = DeadlineFactory(owner=user)
    response = auth_client.patch(f'{P}/deadlines/{deadline.id}/', {'status': status}, format='json')
    assert response.status_code == 200
    deadline.refresh_from_db()
    assert deadline.status == status


def test_deadlines_are_listed_soonest_first_and_filter_by_matter(auth_client, user):
    matter = MatterFactory(owner=user)
    later = DeadlineFactory(owner=user, due_date=date(2026, 12, 20), matter=matter)
    sooner = DeadlineFactory(owner=user, due_date=date(2026, 11, 5))

    everything = auth_client.get(f'{P}/deadlines/').json()['results']
    for_matter = auth_client.get(f'{P}/deadlines/', {'matter': str(matter.id)}).json()['results']

    assert [row['id'] for row in everything] == [str(sooner.id), str(later.id)]
    assert [row['id'] for row in for_matter] == [str(later.id)]


def test_deadline_rules_are_listed_unpaginated_and_read_only(auth_client):
    DeadlineRuleFactory()
    response = auth_client.get(f'{P}/deadline-rules/')
    assert [rule['key'] for rule in response.json()] == ['istinaf_suresi_hmk']
    assert auth_client.post(f'{P}/deadline-rules/', {'key': 'x'}, format='json').status_code == 405


# --- petition templates ------------------------------------------------------

def test_list_petition_templates(auth_client):
    PetitionTemplateFactory()
    body = auth_client.get(f'{P}/templates/').json()
    assert [(t['key'], t['merge_fields']) for t in body] == [('dava_dilekcesi', ['mahkeme_adi', 'davaci_adi'])]


def test_render_template_substitutes_values(auth_client):
    PetitionTemplateFactory()
    response = auth_client.post(f'{P}/templates/dava_dilekcesi/render/', {
        'values': {'mahkeme_adi': 'İstanbul 3. Sulh Hukuk Mahkemesi', 'davaci_adi': 'Ayşe Yılmaz'},
    }, format='json')
    assert response.status_code == 200
    assert response.json()['rendered'] == 'İstanbul 3. Sulh Hukuk Mahkemesi — DAVACI: Ayşe Yılmaz'


def test_render_template_marks_missing_values(auth_client):
    PetitionTemplateFactory()
    response = auth_client.post(f'{P}/templates/dava_dilekcesi/render/', {'values': {'davaci_adi': 'Ayşe'}}, format='json')
    assert response.json()['rendered'] == '[mahkeme_adi] — DAVACI: Ayşe'


def test_render_unknown_template(auth_client):
    assert auth_client.post(f'{P}/templates/yok/render/', {'values': {}}, format='json').status_code == 404


@pytest.mark.parametrize('path', ['matters/', 'matter-links/', 'folders/', 'library-items/', 'deadlines/',
                                  'deadline-rules/', 'templates/'])
def test_practice_endpoints_require_authentication(api_client, path):
    assert api_client.get(f'{P}/{path}').status_code == 401
