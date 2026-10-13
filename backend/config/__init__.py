# Import the Celery app whenever Django starts, so @shared_task decorators
# bind to it regardless of which process (web, worker, shell) loaded them.
from .celery import app as celery_app

__all__ = ('celery_app',)
