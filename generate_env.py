#!/usr/bin/env python3
"""Create .env file with actual secrets."""
import subprocess
import secrets

django_secret = secrets.token_urlsafe(32)
postgres_password = secrets.token_urlsafe(32)

env_content = f"""DJANGO_SECRET_KEY={django_secret}
DJANGO_ALLOWED_HOSTS=lawintel.net
CORS_ALLOWED_ORIGINS=https://lawintel.net
CSRF_TRUSTED_ORIGINS=https://lawintel.net
POSTGRES_PASSWORD={postgres_password}
CELERY_BROKER_URL=redis://redis:6379/0
CACHE_URL=redis://redis:6379/1
FRONTEND_URL=https://lawintel.net
SITE_ADDRESS=lawintel.net
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
EMAIL_VERIFICATION_REQUIRED=false
WEB_CONCURRENCY=4
WORKER_CONCURRENCY=2
CRAWL_CONCURRENCY=4
"""

with open("/opt/lawintel/deploy/.env", "w") as f:
    f.write(env_content)

print("Created .env file")
print(f"DJANGO_SECRET_KEY={django_secret}")
print(f"POSTGRES_PASSWORD={postgres_password}")