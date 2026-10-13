"""Production. Every secret and host comes from the environment, and a
missing one stops the process at startup rather than falling back to a
development default."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False


def _required(name: str) -> str:
    value = os.environ.get(name, '')  # noqa: F405
    if not value:
        raise ImproperlyConfigured(f'{name} must be set in production.')
    return value


SECRET_KEY = _required('DJANGO_SECRET_KEY')
ALLOWED_HOSTS = _required('DJANGO_ALLOWED_HOSTS').split(',')
CORS_ALLOWED_ORIGINS = _required('CORS_ALLOWED_ORIGINS').split(',')
_required('DATABASE_URL')
_required('CELERY_BROKER_URL')

# TLS is terminated at the reverse proxy, which forwards the original scheme.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True

STATIC_ROOT = BASE_DIR / 'staticfiles'  # noqa: F405
