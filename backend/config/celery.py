"""Celery application. Workers and the beat scheduler are started with
`celery -A config worker` / `celery -A config beat` (see the root Makefile).
Tasks live in each app's own `tasks.py` and are discovered automatically."""

import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')

app = Celery('lawintel')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
