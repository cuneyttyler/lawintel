"""Load BAAI/bge-m3 chunk Parquet shards produced by scripts/runpod_embed.py
into PostgreSQL (`documents_documentchunk` + `documents_document.embedding`).

Usage on Hetzner (inside deploy-web-1):
    python manage.py load_hf_vectors /tmp/vectors/*.parquet
"""

from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.documents.models import Document, DocumentChunk
from apps.jurisdictions.models import Source


class Command(BaseCommand):
    help = 'Load precomputed BAAI/bge-m3 chunk Parquet files into Postgres'

    def add_arguments(self, parser):
        parser.add_argument('paths', nargs='+', help='Parquet file paths')
        parser.add_argument('--batch-size', type=int, default=1000)

    def handle(self, *args, **options):
        import pyarrow.parquet as pq

        sources = {s.key: s.id for s in Source.objects.all()}
        batch_size = options['batch_size']
        total = 0

        for path_str in options['paths']:
            path = Path(path_str)
            if not path.exists():
                continue
            self.stdout.write(f'Loading {path.name}...')
            pf = pq.ParquetFile(path)
            for rg in range(pf.num_row_groups):
                rows = pf.read_row_group(rg).to_pylist()
                keys = {(sources.get(r['source_key']), r['external_id']) for r in rows if r['source_key'] in sources}
                ext_ids = {ext for _, ext in keys}
                doc_map = {
                    (d.source_id, d.external_id): d
                    for d in Document.objects.filter(external_id__in=ext_ids).only('id', 'source_id', 'external_id', 'embedding')
                }

                chunk_objs = []
                docs_to_update = {}
                for r in rows:
                    sid = sources.get(r['source_key'])
                    doc = doc_map.get((sid, r['external_id']))
                    if not doc:
                        continue
                    vec = r['embedding']
                    chunk_objs.append(DocumentChunk(
                        document_id=doc.id,
                        chunk_index=r['chunk_index'],
                        text=r['text'],
                        token_count=len(r['text'].split()),
                        embedding=vec,
                    ))
                    if r['chunk_index'] == 0 and doc.embedding is None:
                        doc.embedding = vec
                        docs_to_update[doc.id] = doc

                    if len(chunk_objs) >= batch_size:
                        with transaction.atomic():
                            DocumentChunk.objects.bulk_create(chunk_objs, ignore_conflicts=True)
                        total += len(chunk_objs)
                        chunk_objs.clear()

                if chunk_objs:
                    with transaction.atomic():
                        DocumentChunk.objects.bulk_create(chunk_objs, ignore_conflicts=True)
                    total += len(chunk_objs)
                if docs_to_update:
                    Document.objects.bulk_update(list(docs_to_update.values()), ['embedding'])
                self.stdout.write(f'Loaded {total} chunks...')

        self.stdout.write(self.style.SUCCESS(f'Done. Loaded {total} chunks.'))
