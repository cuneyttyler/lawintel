"""Checks on the plumbing itself: database engine, task queue, factories."""

from django.db import connection

from apps.api.tasks import ping
from apps.documents.models import Document

from .factories import DocumentFactory, UserFactory


def test_tests_run_on_postgresql(db):
    assert connection.vendor == 'postgresql'


def test_health_endpoint_is_public(api_client, db):
    response = api_client.get('/api/v1/health/')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_protected_endpoint_rejects_anonymous(api_client, db):
    assert api_client.get('/api/v1/auth/me/').status_code == 401


def test_auth_client_fixture_is_authenticated(auth_client, user):
    response = auth_client.get('/api/v1/auth/me/')
    assert response.status_code == 200
    assert response.json()['email'] == user.email


def test_celery_task_runs_inline_in_tests():
    assert ping.delay().get(timeout=1) == 'pong'


def test_user_factory_sets_a_usable_password(db):
    user = UserFactory(password='s3cret-pass-phrase')
    assert user.check_password('s3cret-pass-phrase')


def test_document_factory_derives_search_fields(db):
    doc = DocumentFactory(title='Güncelleme', full_text='Kira bedelinin güncellenmesi.')
    assert doc.source.key == 'tr-yargitay'
    assert 'guncellenmesi' in doc.normalized_text
    assert len(doc.content_hash) == 64
    assert Document.objects.count() == 1
