"""One-time backfill for Document.normalized_text (product.md §14 — the
Turkish-diacritic-insensitive search fix). New documents get this populated
at ingestion automatically (apps.ingestion.crawler / apps.search.retrieval);
this command only exists for rows that predate the field."""

from django.core.management.base import BaseCommand

from apps.documents.models import Document
from apps.search.text import normalize_turkish


class Command(BaseCommand):
    help = "Backfill Document.normalized_text for rows ingested before it existed."

    def handle(self, *args, **options):
        qs = Document.objects.filter(normalized_text='')
        total = qs.count()
        updated = 0
        for doc in qs.iterator():
            doc.normalized_text = normalize_turkish(f'{doc.title} {doc.full_text}')
            doc.save(update_fields=['normalized_text'])
            updated += 1
        self.stdout.write(self.style.SUCCESS(f'Backfilled {updated}/{total} documents.'))
