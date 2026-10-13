"""Test runs (pytest). Same database engine as production; everything that
would reach outside the process is switched off or made synchronous."""

from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = 'test-only-secret-key-long-enough-for-hs256-signing'

# Tasks run inline, in the calling process, so a test can assert on their
# effects without a broker or a worker.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# The default PBKDF2 hasher is deliberately slow; tests create many users.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# No test should depend on a real provider key being present in the
# developer's .env.
ANTHROPIC_API_KEY = ''

EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Nothing cached between tests: each one builds its own data.
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}
