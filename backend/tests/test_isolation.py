"""One user must never read, change, delete or attach to another user's
data. Every user-owned object type is covered twice: direct access by id,
and being referenced from the body of a write."""

import pytest

from apps.practice.models import MatterLink
from apps.uyap.models import UyapBridgeDevice

from .factories import (
    CaseFileFactory,
    ChatSessionFactory,
    DeadlineFactory,
    DocumentFactory,
    FolderFactory,
    LibraryItemFactory,
    MatterFactory,
)

pytestmark = pytest.mark.django_db

P = '/api/v1/practice'


def _matter_link(owner):
    return MatterLink.objects.create(matter=MatterFactory(owner=owner), document=DocumentFactory())


def _device(owner):
    return UyapBridgeDevice.issue(owner=owner, name='Ofis')[0]


# (label, list url, factory taking the owner, a valid PATCH body or None if the endpoint is not writable)
OWNED = [
    ('matter', f'{P}/matters/', lambda o: MatterFactory(owner=o), {'title': 'ele geçirildi'}),
    ('matter-link', f'{P}/matter-links/', _matter_link, {}),
    ('folder', f'{P}/folders/', lambda o: FolderFactory(owner=o), {'name': 'ele geçirildi'}),
    ('library-item', f'{P}/library-items/', lambda o: LibraryItemFactory(owner=o), {'note': 'ele geçirildi'}),
    ('deadline', f'{P}/deadlines/', lambda o: DeadlineFactory(owner=o), {'status': 'done'}),
    ('chat-session', '/api/v1/chat/sessions/', lambda o: ChatSessionFactory(owner=o), {'title': 'ele geçirildi'}),
    ('uyap-device', '/api/v1/uyap/devices/', _device, None),
    ('uyap-case-file', '/api/v1/uyap/case-files/', lambda o: CaseFileFactory(owner=o), None),
]
IDS = [row[0] for row in OWNED]


@pytest.mark.parametrize('label,url,make,patch_body', OWNED, ids=IDS)
def test_cannot_read_another_users_object(auth_client, other_user, label, url, make, patch_body):
    theirs = make(other_user)
    assert auth_client.get(f'{url}{theirs.pk}/').status_code == 404


@pytest.mark.parametrize('label,url,make,patch_body', OWNED, ids=IDS)
def test_list_excludes_another_users_objects(auth_client, user, other_user, label, url, make, patch_body):
    mine, theirs = make(user), make(other_user)
    body = auth_client.get(url).json()
    rows = body['results'] if isinstance(body, dict) else body
    ids = {str(row['id']) for row in rows}
    assert str(mine.pk) in ids
    assert str(theirs.pk) not in ids


@pytest.mark.parametrize('label,url,make,patch_body', OWNED, ids=IDS)
def test_cannot_change_another_users_object(auth_client, other_user, label, url, make, patch_body):
    theirs = make(other_user)
    response = auth_client.patch(f'{url}{theirs.pk}/', patch_body or {}, format='json')
    assert response.status_code in (404, 405)


@pytest.mark.parametrize('label,url,make,patch_body', OWNED, ids=IDS)
def test_cannot_delete_another_users_object(auth_client, other_user, label, url, make, patch_body):
    theirs = make(other_user)
    response = auth_client.delete(f'{url}{theirs.pk}/')
    assert response.status_code in (404, 405)
    assert type(theirs).objects.filter(pk=theirs.pk).exists()
    if label == 'uyap-device':
        theirs.refresh_from_db()
        assert theirs.revoked_at is None


def test_cannot_ask_in_another_users_chat(auth_client, other_user):
    session = ChatSessionFactory(owner=other_user)
    response = auth_client.post(f'/api/v1/chat/sessions/{session.id}/ask_stream/', {'question': 'merhaba'}, format='json')
    assert response.status_code == 404
    assert session.messages.count() == 0


# --- references to another user's objects in a write ------------------------

def test_cannot_open_a_chat_scoped_to_another_users_matter(auth_client, other_user):
    """The dangerous one: matter-scoped chat retrieves the matter's synced
    UYAP documents as sources."""
    matter = MatterFactory(owner=other_user, case_file=CaseFileFactory(owner=other_user))
    response = auth_client.post('/api/v1/chat/sessions/', {'scope_matter': str(matter.id)}, format='json')
    assert response.status_code == 400
    assert 'scope_matter' in response.json()


def test_cannot_create_a_matter_on_another_users_case_file(auth_client, other_user):
    case_file = CaseFileFactory(owner=other_user)
    response = auth_client.post(f'{P}/matters/', {'title': 'x', 'case_file': str(case_file.id)}, format='json')
    assert response.status_code == 400
    assert 'case_file' in response.json()


def test_cannot_repoint_own_matter_at_another_users_case_file(auth_client, user, other_user):
    matter = MatterFactory(owner=user)
    case_file = CaseFileFactory(owner=other_user)
    response = auth_client.patch(f'{P}/matters/{matter.id}/', {'case_file': str(case_file.id)}, format='json')
    assert response.status_code == 400
    matter.refresh_from_db()
    assert matter.case_file is None


def test_cannot_link_a_document_into_another_users_matter(auth_client, other_user):
    matter = MatterFactory(owner=other_user)
    response = auth_client.post(
        f'{P}/matter-links/', {'matter': str(matter.id), 'document': str(DocumentFactory().id)}, format='json',
    )
    assert response.status_code == 400
    assert not MatterLink.objects.exists()


def test_cannot_link_another_users_chat_into_own_matter(auth_client, user, other_user):
    session = ChatSessionFactory(owner=other_user)
    response = auth_client.post(
        f'{P}/matter-links/', {'matter': str(MatterFactory(owner=user).id), 'chat_session': str(session.id)},
        format='json',
    )
    assert response.status_code == 400
    assert not MatterLink.objects.exists()


def test_cannot_file_a_library_item_in_another_users_folder(auth_client, other_user):
    folder = FolderFactory(owner=other_user)
    response = auth_client.post(
        f'{P}/library-items/', {'document': str(DocumentFactory().id), 'folder': str(folder.id)}, format='json',
    )
    assert response.status_code == 400
    assert folder.items.count() == 0


def test_cannot_nest_a_folder_under_another_users_folder(auth_client, other_user):
    parent = FolderFactory(owner=other_user)
    response = auth_client.post(f'{P}/folders/', {'name': 'alt', 'parent': str(parent.id)}, format='json')
    assert response.status_code == 400


def test_cannot_add_a_deadline_to_another_users_matter(auth_client, other_user):
    matter = MatterFactory(owner=other_user)
    response = auth_client.post(
        f'{P}/deadlines/', {'title': 'x', 'due_date': '2026-12-01', 'matter': str(matter.id)}, format='json',
    )
    assert response.status_code == 400
    assert matter.deadlines.count() == 0


def test_filtering_deadlines_by_another_users_matter_returns_nothing(auth_client, other_user):
    matter = MatterFactory(owner=other_user)
    DeadlineFactory(owner=other_user, matter=matter)
    response = auth_client.get(f'{P}/deadlines/', {'matter': str(matter.id)})
    assert response.json()['results'] == []


def test_filtering_library_by_another_users_folder_returns_nothing(auth_client, other_user):
    folder = FolderFactory(owner=other_user)
    LibraryItemFactory(owner=other_user, folder=folder)
    response = auth_client.get(f'{P}/library-items/', {'folder': str(folder.id)})
    assert response.json()['results'] == []
