"""What a UYAP sync sets in motion beyond storing rows: matters, tasks,
notifications, document text, device status."""

import base64
import io
import zipfile
from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Notification
from apps.practice.models import Deadline, Matter, MatterLink
from apps.uyap import sync
from apps.uyap.models import CaseDocumentSync, CaseEvent, CaseFile, CaseHearing, UyapBridgeDevice

from .factories import CaseFileFactory, ChatSessionFactory, DeadlineFactory, DocumentFactory, MatterFactory

pytestmark = pytest.mark.django_db

SYNC = '/api/v1/uyap/sync/case-files/'
NOTIFICATIONS = '/api/v1/notifications/'


@pytest.fixture
def device(user):
    device, token = UyapBridgeDevice.issue(owner=user, name='Ofis Chrome')
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    device.client = client
    return device


def _udf(text: str) -> bytes:
    """A minimal UYAP document: a zip holding content.xml."""
    buffer = io.BytesIO()
    xml = f'<?xml version="1.0" encoding="UTF-8"?><template format_id="1.8"><content><![CDATA[{text}]]></content><properties/></template>'
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('content.xml', xml)
    return buffer.getvalue()


# --- a dosya becomes a matter ------------------------------------------------

def test_a_newly_synced_dosya_gets_a_matter(device, user):
    response = device.client.post(SYNC, {'dosyalar': [
        {'uyap_dosya_no': '2026/101', 'mahkeme': 'Ankara 2. İş Mahkemesi'},
    ]}, format='json')

    case_file = CaseFile.objects.get()
    matter = Matter.objects.get()
    assert (matter.owner, matter.case_file, matter.title) == (user, case_file, 'Ankara 2. İş Mahkemesi 2026/101')
    assert response.json()['case_files'] == {'2026/101': str(case_file.id)}


def test_syncing_the_same_dosya_again_does_not_make_a_second_matter(device):
    for _ in range(3):
        device.client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101', 'mahkeme': 'X'}]}, format='json')
    assert Matter.objects.count() == 1


def test_a_list_sync_without_parties_keeps_the_parties_already_stored(device):
    device.client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101'}]}, format='json')
    case_file = CaseFile.objects.get()
    device.client.post(f'{SYNC}{case_file.id}/parties/', {'parties': [
        {'rol': 'Davacı', 'ad': 'Ayşe Yılmaz'}, {'rol': 'Davalı', 'ad': '  '}, {'rol': 'Davalı', 'ad': 'B Ltd.'},
    ]}, format='json')
    device.client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101'}]}, format='json')

    case_file.refresh_from_db()
    assert case_file.taraflar == [{'rol': 'Davacı', 'ad': 'Ayşe Yılmaz'}, {'rol': 'Davalı', 'ad': 'B Ltd.'}]


# --- hearings become tasks ---------------------------------------------------

@pytest.fixture
def case_file(device, user):
    device.client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101', 'mahkeme': 'Ankara 2. İş Mahkemesi'}]}, format='json')
    return CaseFile.objects.get()


def _sync_hearings(device, case_file, hearings):
    return device.client.post(f'{SYNC}{case_file.id}/hearings/', {'hearings': hearings}, format='json').json()


def test_a_synced_hearing_becomes_a_task_on_its_matter(device, case_file, user):
    result = _sync_hearings(device, case_file, [
        {'uyap_hearing_id': 'h1', 'hearing_date': '2026-12-01T10:30:00+03:00', 'note': 'Ön inceleme'},
    ])

    assert result == {'synced': 1, 'created': 1, 'rescheduled': 0, 'removed': 0}
    task = Deadline.objects.get()
    assert (task.owner, task.source, task.status, task.due_date) == (user, 'auto', 'pending', date(2026, 12, 1))
    assert task.matter == Matter.objects.get()
    assert task.title == 'Duruşma — Ankara 2. İş Mahkemesi 2026/101 (Ön inceleme)'
    assert task.reminder_offsets == [7, 1]


def test_the_task_appears_in_the_users_task_list(device, case_file, auth_client):
    _sync_hearings(device, case_file, [{'hearing_date': '2026-12-01T10:30:00+03:00'}])
    rows = auth_client.get('/api/v1/practice/deadlines/').json()['results']
    assert [(row['source'], row['due_date'], row['hearing'] is not None) for row in rows] == [('auto', '2026-12-01', True)]


def test_a_hearing_late_in_the_evening_lands_on_the_right_local_day(device, case_file):
    _sync_hearings(device, case_file, [{'hearing_date': '2026-12-01T21:30:00Z'}])   # 00:30 the next day in Istanbul
    assert Deadline.objects.get().due_date == date(2026, 12, 2)


def test_syncing_the_same_hearings_again_changes_nothing(device, case_file):
    hearings = [{'uyap_hearing_id': 'h1', 'hearing_date': '2026-12-01T10:30:00+03:00'}]
    _sync_hearings(device, case_file, hearings)
    task_id = Deadline.objects.get().id
    result = _sync_hearings(device, case_file, hearings)

    assert result == {'synced': 1, 'created': 0, 'rescheduled': 0, 'removed': 0}
    assert Deadline.objects.get().id == task_id and CaseHearing.objects.count() == 1
    assert not Notification.objects.exists()


def test_a_rescheduled_hearing_moves_its_task_and_tells_the_lawyer(device, case_file, user):
    _sync_hearings(device, case_file, [{'uyap_hearing_id': 'h1', 'hearing_date': '2026-12-01T10:30:00+03:00'}])
    task = Deadline.objects.get()
    task.status = 'done'
    task.save()

    result = _sync_hearings(device, case_file, [{'uyap_hearing_id': 'h1', 'hearing_date': '2027-01-15T14:00:00+03:00'}])

    assert result['rescheduled'] == 1 and result['created'] == 0
    task.refresh_from_db()
    assert (task.due_date, task.status) == (date(2027, 1, 15), 'pending')   # same task, live again
    notification = Notification.objects.get()
    assert (notification.owner, notification.kind) == (user, 'hearing')
    assert '01.12.2026 10:30' in notification.body and '15.01.2027 14:00' in notification.body
    assert notification.link == f'/dosyalarim/{Matter.objects.get().id}'


def test_without_a_uyap_id_a_changed_date_is_one_hearing_gone_and_one_new(device, case_file):
    _sync_hearings(device, case_file, [{'hearing_date': '2026-12-01T10:30:00+03:00'}])
    old_task = Deadline.objects.get().id
    result = _sync_hearings(device, case_file, [{'hearing_date': '2027-01-15T14:00:00+03:00'}])

    assert (result['created'], result['removed'], result['rescheduled']) == (1, 1, 0)
    assert Deadline.objects.get().id != old_task and Deadline.objects.get().due_date == date(2027, 1, 15)


def test_a_hearing_no_longer_in_uyap_takes_its_task_with_it(device, case_file):
    _sync_hearings(device, case_file, [
        {'uyap_hearing_id': 'h1', 'hearing_date': '2026-12-01T10:30:00+03:00'},
        {'uyap_hearing_id': 'h2', 'hearing_date': '2027-02-01T10:30:00+03:00'},
    ])
    result = _sync_hearings(device, case_file, [{'uyap_hearing_id': 'h2', 'hearing_date': '2027-02-01T10:30:00+03:00'}])

    assert result['removed'] == 1
    assert [d.due_date for d in Deadline.objects.all()] == [date(2027, 2, 1)]


def test_hearings_and_tasks_added_by_hand_are_left_alone(device, case_file, user):
    CaseHearing.objects.create(case_file=case_file, hearing_date='2026-10-05T10:00:00+03:00', source='manual')
    manual_task = DeadlineFactory(owner=user, title='Elle eklenen')

    _sync_hearings(device, case_file, [])

    assert CaseHearing.objects.filter(source='manual').count() == 1
    assert Deadline.objects.filter(id=manual_task.id).exists()


def test_a_hearing_with_an_unreadable_date_is_skipped(device, case_file):
    result = _sync_hearings(device, case_file, [{'hearing_date': 'yarın'}, {'note': 'tarihsiz'}])
    assert result['synced'] == 0 and not Deadline.objects.exists()


# --- procedural history ------------------------------------------------------

def test_events_are_replaced_on_each_sync(device, case_file, auth_client):
    url = f'{SYNC}{case_file.id}/events/'
    device.client.post(url, {'events': [{'event_date': '2026-01-10T09:00:00+03:00', 'description': 'Dava açıldı'}]}, format='json')
    response = device.client.post(url, {'events': [
        {'event_date': '2026-01-10T09:00:00+03:00', 'description': 'Dava açıldı'},
        {'event_date': '2026-03-02T11:00:00+03:00', 'description': 'Tensip zaptı düzenlendi'},
        {'description': '   '},
    ]}, format='json')

    assert response.json() == {'synced': 2}
    assert CaseEvent.objects.count() == 2
    listed = auth_client.get(f'/api/v1/uyap/case-files/{case_file.id}/').json()['events']
    assert [e['description'] for e in listed] == ['Tensip zaptı düzenlendi', 'Dava açıldı']   # newest first


@pytest.mark.parametrize('path', ['parties', 'events'])
def test_the_new_sync_endpoints_reject_another_users_dosya(device, other_user, path):
    theirs = CaseFileFactory(owner=other_user)
    assert device.client.post(f'{SYNC}{theirs.id}/{path}/', {path: []}, format='json').status_code == 404


# --- documents ---------------------------------------------------------------

def test_udf_text_is_extracted():
    assert sync.extract_udf_text(_udf('Dava dilekçesi\r\nSayın Hâkimliğe,   \n\nİstem özeti.')) == (
        'Dava dilekçesi\nSayın Hâkimliğe,\n\nİstem özeti.')


@pytest.mark.parametrize('data', [b'not a zip file', b''])
def test_a_file_that_is_not_a_udf_is_refused(data):
    with pytest.raises(sync.UnreadableDocument):
        sync.extract_udf_text(data)


def test_a_zip_without_content_xml_is_refused():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('other.xml', '<x/>')
    with pytest.raises(sync.UnreadableDocument):
        sync.extract_udf_text(buffer.getvalue())


def test_a_document_sent_as_a_udf_file_is_stored_as_text(device, case_file, auth_client):
    response = device.client.post(f'{SYNC}{case_file.id}/documents/', {'documents': [
        {'uyap_evrak_id': 'e1', 'title': 'Dava Dilekçesi',
         'udf_base64': base64.b64encode(_udf('Davacı vekili alacağın tahsilini talep etmiştir.')).decode()},
        {'uyap_evrak_id': 'e2', 'title': 'Bozuk', 'udf_base64': 'bu base64 değil!!'},
        {'uyap_evrak_id': 'e3', 'title': 'Yalnız başlık'},
    ]}, format='json')

    assert response.json() == {'synced': 3, 'new': 3, 'unreadable': 1}
    assert CaseDocumentSync.objects.get(uyap_evrak_id='e1').full_text == 'Davacı vekili alacağın tahsilini talep etmiştir.'
    listed = auth_client.get(f'/api/v1/uyap/case-files/{case_file.id}/').json()['synced_documents']
    assert {d['title']: d['has_text'] for d in listed} == {'Dava Dilekçesi': True, 'Bozuk': False, 'Yalnız başlık': False}


def test_a_later_sync_without_text_does_not_erase_text_already_stored(device, case_file):
    url = f'{SYNC}{case_file.id}/documents/'
    device.client.post(url, {'documents': [{'uyap_evrak_id': 'e1', 'title': 'Dilekçe', 'full_text': 'metin'}]}, format='json')
    device.client.post(url, {'documents': [{'uyap_evrak_id': 'e1', 'title': 'Dilekçe (güncel ad)'}]}, format='json')
    document = CaseDocumentSync.objects.get()
    assert (document.title, document.full_text) == ('Dilekçe (güncel ad)', 'metin')


def test_the_first_sync_of_a_dosya_is_not_news_but_a_later_new_document_is(device, case_file, user):
    url = f'{SYNC}{case_file.id}/documents/'
    device.client.post(url, {'documents': [
        {'uyap_evrak_id': 'e1', 'title': 'Dava Dilekçesi'}, {'uyap_evrak_id': 'e2', 'title': 'Tensip Zaptı'},
    ]}, format='json')
    assert not Notification.objects.exists()

    device.client.post(url, {'documents': [
        {'uyap_evrak_id': 'e1', 'title': 'Dava Dilekçesi'}, {'uyap_evrak_id': 'e2', 'title': 'Tensip Zaptı'},
        {'uyap_evrak_id': 'e3', 'title': 'Bilirkişi Raporu'},
    ]}, format='json')

    notification = Notification.objects.get()
    assert (notification.owner, notification.kind) == (user, 'new_document')
    assert notification.title == 'Yeni evrak — Ankara 2. İş Mahkemesi 2026/101'
    assert notification.body == 'Bilirkişi Raporu'

    device.client.post(url, {'documents': [{'uyap_evrak_id': 'e3', 'title': 'Bilirkişi Raporu'}]}, format='json')
    assert Notification.objects.count() == 1    # nothing new this time


def test_several_new_documents_make_one_notification(device, case_file):
    url = f'{SYNC}{case_file.id}/documents/'
    device.client.post(url, {'documents': [{'uyap_evrak_id': 'e1', 'title': 'İlk'}]}, format='json')
    device.client.post(url, {'documents': [
        {'uyap_evrak_id': 'e2', 'title': 'Rapor'}, {'uyap_evrak_id': 'e3', 'title': 'Beyan'},
    ]}, format='json')
    notification = Notification.objects.get()
    assert notification.title.startswith('2 yeni evrak') and notification.body == 'Rapor\nBeyan'


# --- device status -----------------------------------------------------------

def test_a_successful_sync_is_recorded_on_the_device(device, auth_client):
    device.client.post(SYNC, {'dosyalar': [{'uyap_dosya_no': '2026/101'}, {'uyap_dosya_no': '2026/102'}]}, format='json')

    listed = auth_client.get('/api/v1/uyap/devices/').json()
    row = (listed['results'] if isinstance(listed, dict) else listed)[0]
    assert row['last_success_at'] is not None and row['last_error'] == ''
    assert row['synced_case_files'] == 2


def test_the_extension_can_report_that_it_could_not_read_uyap(device, user, auth_client):
    status_url = '/api/v1/uyap/sync/status/'
    assert device.client.post(status_url, {'error': 'UYAP API hatası: 500'}, format='json').status_code == 204
    device.client.post(status_url, {'error': 'UYAP API hatası: 500'}, format='json')   # it retries every few minutes

    device.refresh_from_db()
    assert device.last_error == 'UYAP API hatası: 500' and device.last_error_at is not None
    notification = Notification.objects.get()                   # told once, not on every retry
    assert (notification.owner, notification.kind, notification.link) == (user, 'sync_problem', '/ayarlar')

    device.client.post(SYNC, {'dosyalar': []}, format='json')   # it works again
    device.refresh_from_db()
    assert device.last_error == '' and device.last_error_at is None


def test_status_report_needs_a_message_and_a_device_token(device, auth_client):
    assert device.client.post('/api/v1/uyap/sync/status/', {}, format='json').status_code == 400
    assert auth_client.post('/api/v1/uyap/sync/status/', {'error': 'x'}, format='json').status_code in (401, 403)


# --- notifications -----------------------------------------------------------

def test_notifications_are_listed_newest_first_with_an_unread_count(auth_client, user, other_user):
    first = Notification.objects.create(owner=user, kind='new_document', title='Birinci')
    Notification.objects.filter(id=first.id).update(created_at=timezone.now() - timedelta(minutes=5))
    Notification.objects.create(owner=user, kind='hearing', title='İkinci')
    Notification.objects.create(owner=other_user, kind='hearing', title='Başkasının')

    body = auth_client.get(NOTIFICATIONS).json()
    assert [n['title'] for n in body['results']] == ['İkinci', 'Birinci'] and body['unread'] == 2

    assert auth_client.post(f'{NOTIFICATIONS}{first.id}/read/').json()['read_at'] is not None
    assert auth_client.get(NOTIFICATIONS).json()['unread'] == 1
    assert auth_client.post(f'{NOTIFICATIONS}read_all/').json() == {'marked': 1}
    assert auth_client.get(NOTIFICATIONS).json()['unread'] == 0


def test_notifications_are_private(auth_client, api_client, other_user):
    theirs = Notification.objects.create(owner=other_user, kind='hearing', title='Başkasının')
    assert auth_client.post(f'{NOTIFICATIONS}{theirs.id}/read/').status_code == 404
    assert api_client.get(NOTIFICATIONS).status_code == 401
    theirs.refresh_from_db()
    assert theirs.read_at is None


# --- merging the automatic matter into one kept by hand ----------------------

def test_merge_moves_everything_into_the_target_and_removes_the_source(auth_client, user):
    case_file = CaseFileFactory(owner=user)
    automatic = MatterFactory(owner=user, title='Ankara 2. İş Mahkemesi 2026/101', case_file=case_file, notes='UYAP notu')
    mine = MatterFactory(owner=user, title='Yılmaz — işe iade', notes='Kendi notum', client_name='A. Yılmaz')
    task = DeadlineFactory(owner=user, matter=automatic)
    shared_doc, only_auto = DocumentFactory(), DocumentFactory()
    MatterLink.objects.create(matter=automatic, document=shared_doc)
    MatterLink.objects.create(matter=automatic, document=only_auto)
    MatterLink.objects.create(matter=mine, document=shared_doc)
    chat = ChatSessionFactory(owner=user, scope_matter=automatic)

    response = auth_client.post(f'/api/v1/practice/matters/{automatic.id}/merge/', {'into': str(mine.id)}, format='json')

    assert response.status_code == 200 and response.json()['id'] == str(mine.id)
    assert not Matter.objects.filter(id=automatic.id).exists()
    mine.refresh_from_db()
    assert mine.case_file == case_file and mine.client_name == 'A. Yılmaz'
    assert mine.notes == 'Kendi notum\n\nUYAP notu'
    task.refresh_from_db()
    chat.refresh_from_db()
    assert task.matter == mine and chat.scope_matter == mine
    assert sorted(mine.links.values_list('document_id', flat=True)) == sorted([shared_doc.id, only_auto.id])


@pytest.mark.parametrize('into', ['self', 'other-user', 'missing', 'garbage', None])
def test_merge_refuses_an_invalid_target(auth_client, user, other_user, into):
    source = MatterFactory(owner=user)
    target = {'self': source.id, 'other-user': MatterFactory(owner=other_user).id,
              'missing': '00000000-0000-0000-0000-000000000000', 'garbage': 'not-a-uuid', None: None}[into]
    response = auth_client.post(f'/api/v1/practice/matters/{source.id}/merge/',
                                {'into': str(target) if target else None}, format='json')
    assert response.status_code == 400
    assert Matter.objects.filter(id=source.id).exists()


def test_merge_refuses_to_join_two_different_uyap_dosyalar(auth_client, user):
    a = MatterFactory(owner=user, case_file=CaseFileFactory(owner=user))
    b = MatterFactory(owner=user, case_file=CaseFileFactory(owner=user))
    response = auth_client.post(f'/api/v1/practice/matters/{a.id}/merge/', {'into': str(b.id)}, format='json')
    assert response.status_code == 400 and Matter.objects.count() == 2


def test_cannot_merge_another_users_matter(auth_client, user, other_user):
    theirs = MatterFactory(owner=other_user)
    mine = MatterFactory(owner=user)
    assert auth_client.post(f'/api/v1/practice/matters/{theirs.id}/merge/', {'into': str(mine.id)}, format='json').status_code == 404


def test_the_demo_seed_produces_a_matter_with_a_hearing_task(user, auth_client):
    from django.core.management import call_command

    call_command('seed_demo_uyap_data', email=user.email, verbosity=0)
    call_command('seed_demo_uyap_data', email=user.email, verbosity=0)   # safe to run twice

    matter = Matter.objects.get()
    assert matter.title.startswith('[DEMO]') and matter.case_file is not None
    assert Deadline.objects.filter(owner=user, source='auto', matter=matter).count() == 1
    body = auth_client.get(f'/api/v1/uyap/case-files/{matter.case_file_id}/').json()
    assert (len(body['hearings']), len(body['events']), len(body['synced_documents']), len(body['taraflar'])) == (1, 3, 2, 2)
