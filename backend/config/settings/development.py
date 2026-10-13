"""Local development. Insecure defaults are fine here and nowhere else."""

from .base import *  # noqa: F401,F403

DEBUG = os.environ.get('DJANGO_DEBUG', 'true').lower() == 'true'  # noqa: F405
