import pytest
from rest_framework.test import APIClient

from .factories import UserFactory


@pytest.fixture(autouse=True)
def no_external_calls(monkeypatch):
    """No test reaches a government site or loads the embedding model unless
    it asks to. Search and chat would otherwise do both: the live leg is
    replaced with "found nothing" and the query embedding with "not
    available", which leaves search running on its lexical leg. Tests about
    the live or semantic legs patch these again themselves."""
    monkeypatch.setattr('apps.search.retrieval.live_search_and_ingest', lambda *a, **kw: [])
    monkeypatch.setattr('apps.search.embeddings.embed_query_within', lambda *a, **kw: None)
    monkeypatch.setattr('apps.search.embeddings.embed_batch_isolated', lambda *a, **kw: None)


@pytest.fixture
def user(db):
    return UserFactory()


@pytest.fixture
def other_user(db):
    return UserFactory()


@pytest.fixture
def staff_user(db):
    return UserFactory(is_staff=True)


@pytest.fixture
def api_client():
    return APIClient()


def _client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def auth_client(user):
    """An API client already authenticated as `user`."""
    return _client_for(user)


@pytest.fixture
def staff_client(staff_user):
    return _client_for(staff_user)
