"""Backend for the browser tests (frontend/e2e). Its own database, rebuilt
on every run by scripts/e2e_server.py, and nothing that leaves the machine:
no live government-site search, no embedding model, no AI provider."""

from .development import *  # noqa: F401,F403

DATABASES['default']['NAME'] = 'lawintel_e2e'  # noqa: F405

LIVE_SEARCH_ENABLED = False
EMBEDDINGS_ENABLED = False
ANTHROPIC_API_KEY = ''
# The chat screen is exercised against a deterministic stand-in "model"
# (apps.rag.providers._fake_stream_chat), never a real provider.
AI_FAKE_PROVIDER = True

# Every browser test registers its own account from the same address.
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'] = {  # noqa: F405
    scope: '10000/min' for scope in REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']  # noqa: F405
}
EMAIL_VERIFICATION_REQUIRED = False
# Written to a file per message, so a browser test can read the link in it.
EMAIL_BACKEND = 'django.core.mail.backends.filebased.EmailBackend'
EMAIL_FILE_PATH = BASE_DIR / '.cache' / 'e2e-mail'  # noqa: F405

CORS_ALLOWED_ORIGINS = ['http://localhost:5191', 'http://127.0.0.1:5191']
# Queued tasks go nowhere: starting a crawl from the browser tests must
# create the job without a worker ever running it against a real site.
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'
