"""Directory app: lawyer and law office data for lawyer search (product.md §9)."""

from django.apps import AppConfig


class DirectoryConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.directory'
    verbose_name = 'Directory'
