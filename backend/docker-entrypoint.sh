#!/bin/sh
# Only the web container sets RUN_MIGRATIONS=1, so the worker and the
# scheduler never race it to migrate the database.
set -e

if [ "$RUN_MIGRATIONS" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput --verbosity 0
fi

exec "$@"
