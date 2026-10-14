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
# The container health check asks over plain HTTP from inside the machine.
SECURE_REDIRECT_EXEMPT = [r'^api/v1/health/']
# The Django admin posts forms; behind the proxy it needs to be told which
# origins those may come from.
CSRF_TRUSTED_ORIGINS = os.environ.get('CSRF_TRUSTED_ORIGINS', ','.join(CORS_ALLOWED_ORIGINS)).split(',')  # noqa: F405

# Static files (only the Django admin has any) are served by the app itself,
# compressed and with far-future cache headers.
STATIC_ROOT = BASE_DIR / 'staticfiles'  # noqa: F405
MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')  # noqa: F405
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# Error tracking, when a DSN is given. No request bodies or user details are
# sent: they can contain case material.
if os.environ.get('SENTRY_DSN'):  # noqa: F405
    import sentry_sdk

    sentry_sdk.init(
        dsn=os.environ['SENTRY_DSN'],  # noqa: F405
        environment=os.environ.get('SENTRY_ENVIRONMENT', 'production'),  # noqa: F405
        send_default_pii=False,
        max_request_body_size='never',
        traces_sample_rate=float(os.environ.get('SENTRY_TRACES_SAMPLE_RATE', '0')),  # noqa: F405
    )

# Rate limits are counted in the cache, so every web process must share it.
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': os.environ.get('CACHE_URL') or os.environ['CELERY_BROKER_URL'],  # noqa: F405
    }
}
REST_FRAMEWORK['NUM_PROXIES'] = int(os.environ.get('NUM_PROXIES', '1'))  # noqa: F405

# Real mail is the default, and then its server must be configured:
# verification and password reset depend on it. Before launch the mail can
# be written to the log instead (EMAIL_BACKEND=...console.EmailBackend);
# turn EMAIL_VERIFICATION_REQUIRED off with it, since nobody receives the link.
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')  # noqa: F405
if EMAIL_BACKEND.endswith('smtp.EmailBackend'):
    _required('EMAIL_HOST')
_required('FRONTEND_URL')
EMAIL_VERIFICATION_REQUIRED = os.environ.get('EMAIL_VERIFICATION_REQUIRED', 'true').lower() == 'true'  # noqa: F405
