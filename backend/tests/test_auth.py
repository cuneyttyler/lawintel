import pytest

from apps.accounts.models import User

from .factories import UserFactory

pytestmark = pytest.mark.django_db

REGISTER = '/api/v1/auth/register/'
LOGIN = '/api/v1/auth/login/'
REFRESH = '/api/v1/auth/refresh/'
ME = '/api/v1/auth/me/'


def _payload(**overrides):
    return {'email': 'ayse@example.com', 'username': 'ayse', 'password': 'uzun-ve-guclu-bir-parola',
            'accept_terms': True, **overrides}


def test_register_creates_a_free_user_and_returns_tokens(api_client):
    response = api_client.post(REGISTER, _payload(), format='json')

    assert response.status_code == 201
    body = response.json()
    assert body['access'] and body['refresh']
    assert body['user']['email'] == 'ayse@example.com'
    assert body['user']['tier'] == 'free'
    assert body['user']['is_staff'] is False
    assert 'password' not in body['user']
    assert User.objects.get(email='ayse@example.com').check_password('uzun-ve-guclu-bir-parola')


def test_register_tokens_authenticate_the_new_user(api_client):
    access = api_client.post(REGISTER, _payload(), format='json').json()['access']
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
    assert api_client.get(ME).json()['email'] == 'ayse@example.com'


@pytest.mark.parametrize('password', [
    'kisa1',                # too short
    '12345678901',          # numeric only
    'password',             # common
    'ayse@example.com',     # same as the email
])
def test_register_rejects_weak_passwords(api_client, password):
    response = api_client.post(REGISTER, _payload(password=password), format='json')
    assert response.status_code == 400
    assert 'password' in response.json()
    assert not User.objects.exists()


def test_register_rejects_a_duplicate_email(api_client):
    UserFactory(email='ayse@example.com')
    response = api_client.post(REGISTER, _payload(username='baska'), format='json')
    assert response.status_code == 400
    assert 'email' in response.json()


@pytest.mark.parametrize('missing', ['email', 'username', 'password'])
def test_register_requires_each_field(api_client, missing):
    payload = _payload()
    del payload[missing]
    response = api_client.post(REGISTER, payload, format='json')
    assert response.status_code == 400
    assert missing in response.json()


def test_login_with_email_and_password(api_client):
    UserFactory(email='ayse@example.com', password='dogru-parola-123')
    response = api_client.post(LOGIN, {'email': 'ayse@example.com', 'password': 'dogru-parola-123'}, format='json')
    assert response.status_code == 200
    assert set(response.json()) == {'access', 'refresh'}


def test_login_rejects_a_wrong_password(api_client):
    UserFactory(email='ayse@example.com', password='dogru-parola-123')
    response = api_client.post(LOGIN, {'email': 'ayse@example.com', 'password': 'yanlis'}, format='json')
    assert response.status_code == 401
    assert 'detail' in response.json()


def test_login_rejects_an_unknown_email(api_client):
    response = api_client.post(LOGIN, {'email': 'yok@example.com', 'password': 'x'}, format='json')
    assert response.status_code == 401


def test_refresh_issues_a_new_access_token_and_rotates_the_refresh_token(api_client):
    UserFactory(email='ayse@example.com', password='dogru-parola-123')
    tokens = api_client.post(LOGIN, {'email': 'ayse@example.com', 'password': 'dogru-parola-123'}, format='json').json()

    response = api_client.post(REFRESH, {'refresh': tokens['refresh']}, format='json')

    assert response.status_code == 200
    body = response.json()
    assert body['access']
    assert body['refresh'] != tokens['refresh']


def test_refresh_rejects_garbage(api_client):
    assert api_client.post(REFRESH, {'refresh': 'not-a-token'}, format='json').status_code == 401


def test_me_requires_authentication(api_client):
    assert api_client.get(ME).status_code == 401
    assert api_client.patch(ME, {'default_response_mode': 'professional'}, format='json').status_code == 401


def test_me_rejects_an_invalid_token(api_client):
    api_client.credentials(HTTP_AUTHORIZATION='Bearer not-a-token')
    assert api_client.get(ME).status_code == 401


def test_me_updates_the_default_response_mode(auth_client, user):
    response = auth_client.patch(ME, {'default_response_mode': 'professional'}, format='json')
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.default_response_mode == 'professional'


def test_me_rejects_an_unknown_response_mode(auth_client):
    response = auth_client.patch(ME, {'default_response_mode': 'shouting'}, format='json')
    assert response.status_code == 400


def test_me_cannot_raise_its_own_tier_or_staff_flag(auth_client, user):
    response = auth_client.patch(ME, {'tier': 'enterprise', 'is_staff': True}, format='json')
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.tier == 'free'
    assert user.is_staff is False
