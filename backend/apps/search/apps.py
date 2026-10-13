import os
import sys
import threading

from django.apps import AppConfig


class SearchConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.search'
    label = 'search'

    def ready(self):
        # Warm the embedding worker at server startup instead of on the
        # first real search/chat request — observed directly: the first
        # call anywhere pays the full torch/sentence_transformers import +
        # model load cost (~60-90s on this dev machine), during which the
        # UI's rerank step just spins with no ETA and reasonably reads as
        # "stuck" even though it isn't. Runs in a background thread so
        # server startup itself isn't blocked for a minute.
        serving = 'runserver' in sys.argv or any(
            name in (sys.argv[0] if sys.argv else '') for name in ('uvicorn', 'gunicorn', 'daphne', 'hypercorn')
        )
        if not serving:
            return  # only a web server needs a warm worker — not migrate/shell/test/celery
        from django.conf import settings

        if not settings.EMBEDDINGS_ENABLED:
            return
        if 'runserver' in sys.argv and os.environ.get('RUN_MAIN') != 'true':
            # `manage.py runserver`'s autoreloader calls ready() in both its
            # watcher process (never serves requests) and the actual server
            # subprocess (RUN_MAIN='true') — warming up in the watcher too
            # would just double memory usage for a worker nothing ever uses.
            return

        def _warm():
            from .embeddings import embed_batch_isolated
            embed_batch_isolated([('warm-up', 'query')], timeout=180.0)

        threading.Thread(target=_warm, daemon=True).start()
