"""
Settings shared by every environment. Never used directly — import through
config.settings.development / .test / .production, which each set the
handful of things that differ.
"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'django-insecure-dev-only-change-me')

DEBUG = os.environ.get('DJANGO_DEBUG', 'true').lower() == 'true'

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.postgres',
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'apps.accounts',
    'apps.jurisdictions',
    'apps.documents',
    'apps.search',
    'apps.rag',
    'apps.uyap',
    'apps.practice',
    'apps.ingestion',
    'apps.directory',
    'apps.api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'apps.api.middleware.AdminLoginThrottleMiddleware',
    'apps.api.middleware.WebActivityMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
# Where the Django admin is mounted (config/urls.py and the admin sign-in limit).
# Not "admin/": in production the app and the API share one address, and
# /admin/... is the app's own admin panel (Admin Paneli).
ADMIN_URL_PATH = 'django-admin/'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # Checked before app_dirs, so templates/admin/index.html here
        # overrides django.contrib.admin's own (which deliberately blanks
        # the nav-sidebar block on the index page — everything else uses
        # the sidebar, index.html is the one exception; overridden so
        # navigation stays consistent everywhere in the admin panel).
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database
# PostgreSQL everywhere (development-plan-v2.md §2) — full-text and vector
# search at corpus scale need it, and running tests on a different engine
# than production hides exactly the bugs worth catching. The default points
# at the `postgres` service in the root docker-compose.yml.
# Connections are opened per request and closed at its end (conn_max_age=0).
# Both alternatives were tried under scripts/load_test.py and both failed:
#   - Kept-open connections (conn_max_age=60). Under ASGI each request runs
#     on its own thread and a kept-open connection belongs to its thread:
#     thirty simultaneous users on one process held seventy connections and
#     PostgreSQL refused the next.
#   - Django's connection pool (OPTIONS['pool']). Django reports an
#     unhandled error on a different thread from the request's; when the
#     report touches the database there (printing a queryset in a traceback
#     is enough), that pooled connection is never handed back. A burst of
#     errors emptied the pool for good and every later request failed.
# If connection set-up ever becomes the bottleneck, put PgBouncer in front
# of PostgreSQL rather than pooling inside the process.
DATABASES = {
    'default': dj_database_url.config(
        env='DATABASE_URL',
        default='postgres://lawintel:lawintel@127.0.0.1:5433/lawintel',
        conn_max_age=0,
    )
}

# --- Background jobs (Celery) ---
# Broker default matches the `redis` service in docker-compose.yml.

CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://127.0.0.1:6380/0')
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', CELERY_BROKER_URL)
CELERY_TIMEZONE = 'Europe/Istanbul'
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Crawl steps have a queue of their own. A step spends most of its time
# waiting on a court's site (one request a second per site), so it wants
# many cheap slots; the default queue (embeddings, reminders, the digest,
# starting the daily runs) wants few. Sharing two slots, a long embedding
# run stalled every crawl, and five daily jobs plus a backfill queued
# behind each other far below the pace the sites would allow.
CELERY_TASK_ROUTES = {'apps.ingestion.tasks.crawl_step': {'queue': 'crawl'}}

# Scheduled jobs (run by `celery -A config beat`).
from celery.schedules import crontab  # noqa: E402

CELERY_BEAT_SCHEDULE = {
    # The daily crawl, twice a day: 03:00, when the court sites are
    # quietest, and 15:00 for what was published in the morning. On Sunday
    # night it reads listings to the end (see crawler.start_daily_job).
    'daily-crawl-night': {
        'task': 'apps.ingestion.tasks.start_incremental_crawls',
        'schedule': crontab(hour=3, minute=0, day_of_week='1-6'),
    },
    'daily-crawl-night-thorough': {
        'task': 'apps.ingestion.tasks.start_incremental_crawls',
        'schedule': crontab(hour=3, minute=0, day_of_week=0),
        'kwargs': {'thorough': True},
    },
    'daily-crawl-afternoon': {
        'task': 'apps.ingestion.tasks.start_incremental_crawls',
        'schedule': crontab(hour=15, minute=0),
    },
    'embed-pending-documents': {
        'task': 'apps.search.tasks.embed_pending_documents',
        'schedule': 120.0,
    },
    # 07:30: what went wrong in the last day, e-mailed to ADMINS if anything did.
    'operations-digest': {
        'task': 'apps.api.tasks.send_operations_digest',
        'schedule': crontab(hour=7, minute=30),
    },
    # 08:00 Istanbul time: deadline reminders for the day.
    'deadline-reminders': {
        'task': 'apps.practice.tasks.send_deadline_reminders',
        'schedule': crontab(hour=8, minute=0),
    },
}

# How far back the daily crawl re-reads sources that list by date. Courts
# publish decisions with a delay, so this is deliberately more than a day.
CRAWL_INCREMENTAL_LOOKBACK_DAYS = int(os.environ.get('CRAWL_INCREMENTAL_LOOKBACK_DAYS', '14'))
# Seconds between requests to each pace group (crawler._pace): a site, or
# sites behind the same infrastructure, which limits us as one client.
CRAWL_PACE_SECONDS = {
    # Yargıtay, Danıştay, UYAP Emsal. Their firewall refused 3 s and 6 s and
    # held at 12 s (2026-10-14); 5 s is the floor the adaptive pace
    # (crawler.slow_down/speed_up) works up from.
    'adalet-karararama': int(os.environ.get('CRAWL_PACE_ADALET_SECONDS', '5')),
    'tr-mevzuat': int(os.environ.get('CRAWL_PACE_MEVZUAT_SECONDS', '2')),
    'tr-aym': int(os.environ.get('CRAWL_PACE_AYM_SECONDS', '1')),
}

# For sources with no date listing: the daily run stops after this many
# listing pages in a row with nothing new.
CRAWL_DAILY_KNOWN_PAGES = int(os.environ.get('CRAWL_DAILY_KNOWN_PAGES', '3'))
# The operations digest warns when a source has had no finished daily run
# for this long (two runs a day, so 36 hours is three missed runs).
CRAWL_DAILY_STALE_HOURS = int(os.environ.get('CRAWL_DAILY_STALE_HOURS', '36'))

AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'tr'
TIME_ZONE = 'Europe/Istanbul'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- DRF / JWT ---

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'EXCEPTION_HANDLER': 'apps.api.exceptions.exception_handler',
    # Per scope; a view opts in by naming one (apps/api/throttling.py).
    # login, register, password_reset and public are counted per address,
    # the rest per signed-in user.
    'DEFAULT_THROTTLE_RATES': {
        'login': '10/min',
        'register': '10/hour',
        'password_reset': '5/hour',
        'public': '30/min',
        'search': '60/min',
        'ai': '20/min',
    },
    # How many reverse proxies sit in front of the app, so the client's own
    # address is read from X-Forwarded-For. None trusts the header as sent.
    'NUM_PROXIES': int(os.environ['NUM_PROXIES']) if os.environ.get('NUM_PROXIES') else None,
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=14),
    'ROTATE_REFRESH_TOKENS': True,
    # A token carries a hash of the password it was issued under and is
    # refused once the password changes: changing or resetting a password
    # signs every other browser out.
    'CHECK_REVOKE_TOKEN': True,
}

# --- CORS (Vue dev server) ---

CORS_ALLOWED_ORIGINS = os.environ.get(
    'CORS_ALLOWED_ORIGINS', 'http://localhost:5181,http://127.0.0.1:5181'
).split(',')

# django-cors-headers' default allowlist doesn't include this — it's a
# custom header the frontend sends to skip localtunnel's anti-abuse
# "click to continue" interstitial (harmless no-op against other backends,
# including Cloudflare tunnels, which don't check it).
from corsheaders.defaults import default_headers  # noqa: E402

CORS_ALLOW_HEADERS = list(default_headers) + ['bypass-tunnel-reminder']

# --- Search switches ---
# Both default on. Turning one off degrades search and chat grounding to
# what is left (own index only / keyword order only) instead of failing —
# for running without network access, for browser tests, and as an
# operational kill switch if a government site or the embedding model
# misbehaves.

def _env_flag(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


LIVE_SEARCH_ENABLED = _env_flag('LIVE_SEARCH_ENABLED', True)
EMBEDDINGS_ENABLED = _env_flag('EMBEDDINGS_ENABLED', True)

# The live government sites are searched automatically when the local
# index returns fewer results than this (product-v2.md §3). 1 means "only
# when we found nothing".
SEARCH_MIN_LOCAL_RESULTS = int(os.environ.get('SEARCH_MIN_LOCAL_RESULTS', '1'))
# How long a search waits for the query's embedding before going ahead on
# the lexical leg alone. A warm model answers in tens of milliseconds.
SEARCH_QUERY_EMBED_TIMEOUT = float(os.environ.get('SEARCH_QUERY_EMBED_TIMEOUT', '30'))
# Cosine-distance cutoffs for the semantic leg. Measured with
# multilingual-e5-small on a 112-document sample (2026-10): the best match
# for a relevant legal question sat at 0.09–0.14, and for an unrelated one
# ("çikolatalı kek tarifi") at 0.20–0.21. That is a small sample; re-tune
# both against the Phase 4 benchmark, and whenever the model changes.
#   - a neighbour further than MAX_DISTANCE is left out of the ranking;
#   - with no lexical match at all, only neighbours within
#     ONLY_MAX_DISTANCE count as results (SEARCH_SEMANTIC_ONLY turns that
#     case off entirely).
SEARCH_SEMANTIC_MAX_DISTANCE = float(os.environ.get('SEARCH_SEMANTIC_MAX_DISTANCE', '0.17'))
SEARCH_SEMANTIC_ONLY = _env_flag('SEARCH_SEMANTIC_ONLY', True)
SEARCH_SEMANTIC_ONLY_MAX_DISTANCE = float(os.environ.get('SEARCH_SEMANTIC_ONLY_MAX_DISTANCE', '0.16'))

# Precision threshold for live search semantic re-ranking (cosine SIMILARITY).
# Higher = stricter. 0.6 means vectors must be fairly aligned to pass.
LIVE_SEARCH_PRECISION_SIMILARITY = float(os.environ.get('LIVE_SEARCH_PRECISION_SIMILARITY', '0.60'))

# Minimum number of query keywords that must appear in a document for it to
# be considered a valid match. Helps filter out documents that match only
# generic terms like "vergi", "para", "durum".
SEARCH_MIN_KEYWORD_OVERLAP = int(os.environ.get('SEARCH_MIN_KEYWORD_OVERLAP', '2'))

# Minimum ratio of query keywords that must appear in a document.
# Used alongside SEARCH_MIN_KEYWORD_OVERLAP: required = max(min_overlap, ceil(len(keywords) * ratio))
# Default 0.5 = at least 50% of query keywords must match.
SEARCH_MIN_KEYWORD_RATIO = float(os.environ.get('SEARCH_MIN_KEYWORD_RATIO', '0.5'))

# How close (cosine distance between two documents' embeddings) a decision
# must be to be listed as "similar". A first guess, to be tuned on the real
# corpus like the other distance cutoffs above.
SIMILAR_DOCUMENTS_MAX_DISTANCE = float(os.environ.get('SIMILAR_DOCUMENTS_MAX_DISTANCE', '0.12'))

# --- User uploads ---
# Stored through Django's file storage: the local disk here, object storage
# in production (configured with the deployment, development-plan-v2.md
# Phase 7). Never served directly; the app reads them back itself.
MEDIA_ROOT = BASE_DIR / 'media'
UPLOAD_MAX_BYTES = int(os.environ.get('UPLOAD_MAX_BYTES', str(15 * 1024 * 1024)))
UPLOAD_EXTENSIONS = ('.pdf', '.docx', '.udf', '.txt')

# --- E-mail ---
# Printed to the console unless a real backend is configured. Any SMTP
# provider works: set EMAIL_BACKEND to django.core.mail.backends.smtp.EmailBackend
# and the EMAIL_* variables.
EMAIL_HOST = os.environ.get('EMAIL_HOST') or os.environ.get('SMTP_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT') or os.environ.get('SMTP_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER') or os.environ.get('SMTP_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD') or os.environ.get('SMTP_PASS', '')
EMAIL_USE_TLS = _env_flag('EMAIL_USE_TLS', True)
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST else 'django.core.mail.backends.console.EmailBackend',
)
# Who is told when something needs attention: the daily operations digest
# (apps.api.tasks) and Django's own error e-mails.
ADMINS = [address.strip() for address in os.environ.get('ADMIN_EMAILS', '').split(',') if address.strip()]
SERVER_EMAIL = os.environ.get('SERVER_EMAIL', os.environ.get('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or 'root@localhost'))
EMAIL_SUBJECT_PREFIX = '[LawIntel] '
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', f'LawIntel <{EMAIL_HOST_USER}>' if EMAIL_HOST_USER else 'LawIntel <no-reply@localhost>')
# Where links in e-mails point.
# When on, the AI features refuse an account whose address is unverified.
# Off by default because it is only fair once e-mail is really delivered;
# production.py turns it on.
EMAIL_VERIFICATION_REQUIRED = os.environ.get('EMAIL_VERIFICATION_REQUIRED', 'false').lower() == 'true'

# The version of the terms and the KVKK notice a new account accepts,
# stored on the user. Change it whenever either text changes.
TERMS_VERSION = '2026-10-taslak'

# Monthly allowances per plan; None uses apps.accounts.plans.DEFAULT_PLAN_LIMITS.
PLAN_LIMITS = None

FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5181').rstrip('/')

# --- AI Assistant (product.md §5) ---

ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
ANTHROPIC_MODEL = os.environ.get('ANTHROPIC_MODEL', 'claude-sonnet-5-5')
AI_LLM_PROVIDER = os.environ.get('AI_LLM_PROVIDER', '')
OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY', '')
AI_LLM_MODEL = os.environ.get('AI_LLM_MODEL', '')
