import pytest
from rest_framework.test import APIClient

from apps.uyap.models import CaseDocumentSync, CaseFile, CaseHearing, UyapBridgeDevice

from .factories import CaseFileFactory

pytestmark = pytest.mark.django_db

DEVICES = '/api/v1/uyap/devices/'
SYNC = '/api/v1/uyap/sync/case-files/'


def _device_client(owner, name='Ofis Chrome'):
    device, token = UyapBridgeDevice.issue(owner=owner, name=name)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client, device


# --- pairing -----------------------------------------------------------------

def test_create_device_returns_the_token_once(auth_client, user):
    response = auth_client.post(DEVICES, {'name': 'Ofis Chrome'}, format='json')

    assert response.status_code == 201
    token = response.json()['token']
    device = UyapBridgeDevice.objects.get()
    assert device.owner == user
    assert device.token_hash == UyapBridgeDevice.hash_token(token)
    assert token not in device.token_hash  # only the hash is stored

    listed = auth_client.get(DEVICES).json()
    rows = listed['results'] if isinstance(listed, dict) else listed
    assert [row['name'] for row in rows] == ['Ofis Chrome']
    assert 'token' not in rows[0] and 'token_hash' not in rows[0]
    assert 'token' not in auth_client.get(f'{DEVICES}{device.id}/').json()


def test_revoke_device_keeps_the_row_but_hides_it(auth_client, user):
    _, device = _device_client(user)

    assert auth_client.delete(f'{DEVICES}{device.id}/').status_code == 204

    device.refresh_from_db()
    assert device.revoked_at is not None
    listed = auth_client.get(DEVICES).json()
    assert (listed['results'] if isinstance(listed, dict) else listed) == []


def test_device_cannot_be_edited(auth_client, user):
    _, device = _device_client(user)
    assert auth_client.patch(f'{DEVICES}{device.id}/', {'name': 'x'}, format='json').status_code == 405


# --- sync authentication -----------------------------------------------------

def test_sync_rejects_a_request_without_a_token(api_client):
    assert api_client.post(SYNC, {'dosyalar': []}, format='json').status_code in (401, 403)


def test_sync_rejects_an_unknown_token(api_client):
    api_client.credentials(HTTP_AUTHORIZATION='Bearer made-up-token')
    assert api_client.post(SYNC, {'dosyalar': []}, format='json').status_code in (401, 403)


def test_sync_rejects_the_users_own_login_token(api_client, user):
    """A device token and a login JWT are separate credentials."""
    from rest_framework_simplejwt.tokens import RefreshToken

    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    assert api_client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/1'}]}, format='json').status_code in (401, 403)
    assert not CaseFile.objects.exists()


def test_sync_rejects_a_revoked_token(auth_client, user):
    client, device = _device_client(user)
    assert client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/1'}]}, format='json').status_code == 200

    auth_client.delete(f'{DEVICES}{device.id}/')

    assert client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/2'}]}, format='json').status_code in (401, 403)
    assert CaseFile.objects.count() == 1


def test_sync_records_the_last_sync_time(user):
    client, device = _device_client(user)
    assert device.last_sync_at is None
    client.post(SYNC, {'dosyalar': []}, format='json')
    device.refresh_from_db()
    assert device.last_sync_at is not None


# --- case files --------------------------------------------------------------

def test_sync_case_files_creates_rows_for_the_token_owner(user):
    client, _ = _device_client(user)
    response = client.post(SYNC, {'dosyalar': [
        {'uyap_dosya_no': '2026/101', 'mahkeme': 'Ankara 2. İş Mahkemesi', 'dosya_turu': 'İşe İade',
         'taraflar': [{'rol': 'Davacı', 'ad': 'A'}], 'raw_payload': {'dosyaId': 9}},
        {'uyap_dosya_no': '2026/102'},
    ]}, format='json')

    assert response.status_code == 200
    assert response.json()['synced'] == 2
    first = CaseFile.objects.get(uyap_dosya_no='2026/101')
    assert (first.owner, first.mahkeme, first.dosya_turu) == (user, 'Ankara 2. İş Mahkemesi', 'İşe İade')
    assert first.taraflar == [{'rol': 'Davacı', 'ad': 'A'}]
    assert str(first.id) in response.json()['case_file_ids']


def test_sync_case_files_is_idempotent_and_updates_in_place(user):
    client, _ = _device_client(user)
    client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101', 'mahkeme': 'Eski'}]}, format='json')
    client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101', 'mahkeme': 'Yeni'}]}, format='json')

    assert CaseFile.objects.count() == 1
    assert CaseFile.objects.get().mahkeme == 'Yeni'


def test_sync_case_files_skips_rows_without_a_dosya_no(user):
    client, _ = _device_client(user)
    response = client.post(SYNC, {'dosyalar': [{'mahkeme': 'x'}, {'uyap_dosya_no': ''}]}, format='json')
    assert response.json()['synced'] == 0
    assert not CaseFile.objects.exists()


def test_same_dosya_no_for_two_users_stays_separate(user, other_user):
    for owner in (user, other_user):
        client, _ = _device_client(owner)
        client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101'}]}, format='json')
    assert CaseFile.objects.count() == 2


def test_synced_case_files_are_readable_in_the_app(auth_client, user):
    case_file = CaseFileFactory(owner=user)
    CaseHearing.objects.create(case_file=case_file, hearing_date='2026-12-01T10:00:00+03:00', note='Ön inceleme')
    CaseDocumentSync.objects.create(case_file=case_file, uyap_evrak_id='e1', title='Dava Dilekçesi', full_text='gizli')

    body = auth_client.get(f'/api/v1/uyap/case-files/{case_file.id}/').json()

    assert body['hearings'][0]['note'] == 'Ön inceleme'
    assert body['synced_documents'][0]['title'] == 'Dava Dilekçesi'


# --- hearings ----------------------------------------------------------------

def test_sync_hearings_replaces_uyap_rows_and_keeps_manual_ones(user):
    client, _ = _device_client(user)
    case_file = CaseFileFactory(owner=user)
    CaseHearing.objects.create(case_file=case_file, hearing_date='2026-10-01T10:00:00+03:00', note='eski', source='uyap')
    CaseHearing.objects.create(case_file=case_file, hearing_date='2026-10-05T10:00:00+03:00', note='elle', source='manual')

    response = client.post(f'{SYNC}{case_file.id}/hearings/', {'hearings': [
        {'hearing_date': '2026-12-01T10:00:00+03:00', 'note': 'Ön inceleme'},
        {'note': 'tarihi yok'},
    ]}, format='json')

    assert response.status_code == 200
    assert sorted(case_file.hearings.values_list('note', 'source')) == [('elle', 'manual'), ('Ön inceleme', 'uyap')]


def test_sync_hearings_rejects_another_users_case_file(user, other_user):
    client, _ = _device_client(user)
    case_file = CaseFileFactory(owner=other_user)
    response = client.post(f'{SYNC}{case_file.id}/hearings/', {'hearings': [
        {'hearing_date': '2026-12-01T10:00:00+03:00'},
    ]}, format='json')
    assert response.status_code == 404
    assert not CaseHearing.objects.exists()


# --- documents ---------------------------------------------------------------

def test_sync_documents_upserts_by_evrak_id(user):
    client, _ = _device_client(user)
    case_file = CaseFileFactory(owner=user)
    url = f'{SYNC}{case_file.id}/documents/'

    client.post(url, {'documents': [{'uyap_evrak_id': 'e1', 'title': 'Dava Dilekçesi', 'full_text': 'ilk'}]}, format='json')
    response = client.post(url, {'documents': [
        {'uyap_evrak_id': 'e1', 'title': 'Dava Dilekçesi', 'full_text': 'düzeltilmiş'},
        {'uyap_evrak_id': 'e2', 'title': 'Cevap Dilekçesi'},
        {'title': 'kimliği yok'},
    ]}, format='json')

    assert response.json()['synced'] == 2
    assert case_file.synced_documents.count() == 2
    assert case_file.synced_documents.get(uyap_evrak_id='e1').full_text == 'düzeltilmiş'


def test_sync_documents_rejects_another_users_case_file(user, other_user):
    client, _ = _device_client(user)
    case_file = CaseFileFactory(owner=other_user)
    response = client.post(
        f'{SYNC}{case_file.id}/documents/', {'documents': [{'uyap_evrak_id': 'e1'}]}, format='json',
    )
    assert response.status_code == 404
    assert not CaseDocumentSync.objects.exists()
