from django.core.management.base import BaseCommand

from apps.documents.indexing import index_document
from apps.documents.models import Document


class Command(BaseCommand):
    help = ('Re-reads every stored document: cleans its text, extracts its facts, checks it against its '
            'listing, splits legislation into articles and links citations. Safe to run again.')

    def add_arguments(self, parser):
        parser.add_argument('--source', help='Only this source key, e.g. tr-emsal.')

    def handle(self, *args, **options):
        # Legislation first ("legislation" > "decision"), so decisions find the laws they cite.
        documents = Document.objects.order_by('-doc_type', 'id')
        if options.get('source'):
            documents = documents.filter(source__key=options['source'])
        total = documents.count()
        issues = 0
        for done, document in enumerate(documents.iterator(chunk_size=200), start=1):
            index_document(document)
            issues += bool(document.quality_issues)
            if done % 500 == 0 or done == total:
                self.stdout.write(f'{done}/{total} indexed, {issues} with quality issues')
