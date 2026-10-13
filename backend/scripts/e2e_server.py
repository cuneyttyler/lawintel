"""Starts a throwaway backend for the browser tests: drops and recreates
the `lawintel_e2e` database, migrates, loads the sample data, and serves on
the given port. Started by Playwright (frontend/playwright.config.ts); run
from the backend directory.

    python scripts/e2e_server.py 5011
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings.e2e'

import django  # noqa: E402

django.setup()

import psycopg  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402


def recreate_database() -> None:
    db = settings.DATABASES['default']
    name = db['NAME']
    assert name.endswith('_e2e'), f'refusing to drop {name!r}: not an e2e database'
    with psycopg.connect(
        host=db['HOST'], port=db['PORT'], user=db['USER'], password=db['PASSWORD'],
        dbname='postgres', autocommit=True,
    ) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}"')


if __name__ == '__main__':
    port = sys.argv[1] if len(sys.argv) > 1 else '5011'
    recreate_database()
    call_command('migrate', verbosity=0)
    call_command('seed_sample_data', verbosity=0)
    call_command('seed_practice_data', verbosity=0)

    from django.contrib.auth import get_user_model

    get_user_model().objects.create_user(
        email='staff@example.com', username='staff', password='e2e-staff-parola-123', is_staff=True,
    )
    call_command('runserver', f'127.0.0.1:{port}', '--noreload')
