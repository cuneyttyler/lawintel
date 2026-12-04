"""Import Turkish legislation (Mevzuat) from HuggingFace parquet datasets.

Imports structured legislation fields into the Document table:
  - external_id: unique mevzuat.gov.tr identifier (prefixed to avoid collisions)
  - title: law name
  - doc_type: legislation
  - norm_type: Kanunlar
  - full_text: full law text
  - content_hash: deduplication hash
  - normalized_text: Turkish-folded search text
  - facts: source metadata (source_url, source_type, date_issued, article_count, etc.)

Duplicates are prevented by `external_id` unique constraint +
`ignore_conflicts=True` on bulk_create, plus a pre-flight check of
already-present external_ids.

Usage:
  python manage.py import_mevzuat_laws --source hf [--limit N] [--batch-size B]

HF repo: endomorphosis/ipfs_turkey_laws (927+ in-force Kanunlar from mevzuat.gov.tr)
"""

from __future__ import annotations

import os
import shutil

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType
from apps.search.text import compute_content_hash, normalize_turkish

HF_REPO_ID = 'endomorphosis/ipfs_turkey_laws'


class Command(BaseCommand):
    help = 'Import Turkish legislation from HuggingFace parquet datasets'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source',
            choices=['hf'],
            default='hf',
            help='Data source: hf (HuggingFace parquet)',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=0,
            help='Maximum total documents to import (0 = unlimited)',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=500,
            help='Bulk insert batch size',
        )

    def handle(self, *args, **options):
        limit = options['limit']
        batch_size = options['batch_size']

        # --- Ensure infrastructure exists ---------------------------------
        tr, _ = Country.objects.get_or_create(
            code='TR',
            defaults={'name': 'Türkiye', 'locale': 'tr-TR'},
        )
        st, _ = SourceType.objects.get_or_create(
            key='legislation',
            defaults={'name': 'Mevzuat'},
        )
        mevzuat_src, _ = Source.objects.get_or_create(
            key='tr-mevzuat',
            defaults={
                'country': tr,
                'source_type': st,
                'name': 'Mevzuat Bilgi Sistemi',
                'base_url': 'https://www.mevzuat.gov.tr',
                'adapter_path': 'apps.search.adapters.MevzuatAdapter',
                'is_active': True,
            },
        )

        self._import_from_hf(mevzuat_src, limit, batch_size)

    # ---------------------------------------------------------------------
    # HuggingFace import (structured parquet fields)
    # ---------------------------------------------------------------------
    def _import_from_hf(self, mevzuat_src: Source, limit: int, batch_size: int):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from huggingface_hub import HfApi, hf_hub_download

        api = HfApi()
        files = api.list_repo_files(HF_REPO_ID, repo_type='dataset')
        parquet_files = [f for f in sorted(files) if f.endswith('.parquet')]

        if not parquet_files:
            self.stderr.write(f'No parquet files found in {HF_REPO_ID}')
            return

        total_inserted = 0
        total_skipped = 0
        docs_batch: list[Document] = []

        for rel_path in parquet_files:
            if limit and total_inserted >= limit:
                break
            local_path = hf_hub_download(HF_REPO_ID, rel_path, repo_type='dataset')
            try:
                pf = pq.ParquetFile(local_path)
                for record_batch in pf.iter_batches(batch_size=batch_size):
                    if limit and total_inserted >= limit:
                        break
                    rows = record_batch.to_pylist()
                    existing_ids = self._existing_external_ids(
                        mevzuat_src,
                        [str(r.get('id', '') or '').strip() for r in rows],
                    )
                    for row in rows:
                        if limit and total_inserted >= limit:
                            break
                        title = str(row.get('title', '') or '')
                        text = str(row.get('text', '') or '')
                        ext_id = str(row.get('id', '') or '').strip()
                        if not text or not ext_id:
                            total_skipped += 1
                            continue
                        if ext_id in existing_ids:
                            total_skipped += 1
                            continue
                        # Build structured facts from row metadata
                        facts = {'source_repo': HF_REPO_ID}
                        if row.get('source_url'):
                            facts['source_url'] = row['source_url']
                        if row.get('source_type'):
                            facts['source_type'] = row['source_type']
                        if row.get('date_issued'):
                            facts['date_issued'] = str(row['date_issued'])
                        if row.get('date'):
                            facts['date'] = str(row['date'])
                        if row.get('article_count') is not None:
                            facts['article_count'] = row['article_count']
                        if row.get('law_status'):
                            facts['law_status'] = row['law_status']
                        if row.get('identifier'):
                            facts['identifier'] = row['identifier']
                        if row.get('official_identifier'):
                            facts['official_identifier'] = row['official_identifier']
                        doc = Document(
                            source=mevzuat_src,
                            external_id=ext_id[:120],
                            url=str(row.get('source_url', '') or ''),
                            title=title or ext_id,
                            doc_type=Document.DocType.LEGISLATION,
                            norm_type='Kanunlar',
                            full_text=text,
                            content_hash=compute_content_hash(text),
                            normalized_text=normalize_turkish(f'{title} {text}'),
                            facts=facts,
                        )
                        docs_batch.append(doc)
                        if len(docs_batch) >= batch_size:
                            total_inserted += self._bulk_create(docs_batch)
                            docs_batch.clear()
                            self.stdout.write(f'  Imported {total_inserted} laws so far...')
            finally:
                if os.path.exists(local_path):
                    try:
                        os.remove(local_path)
                    except OSError:
                        pass

        if docs_batch:
            total_inserted += self._bulk_create(docs_batch)

        self.stdout.write(
            self.style.SUCCESS(
                f'Done. Imported {total_inserted} legislation documents, '
                f'skipped {total_skipped} (empty or already present).'
            )
        )

    # ---------------------------------------------------------------------
    def _existing_external_ids(self, source, ext_ids: list[str]) -> set[str]:
        """Return the set of external_ids already present for this source."""
        if not ext_ids:
            return set()
        rows = Document.objects.filter(
            source=source, external_id__in=ext_ids
        ).values_list('external_id', flat=True)
        return set(rows)

    # ---------------------------------------------------------------------
    def _bulk_create(self, docs_batch: list[Document]) -> int:
        with transaction.atomic():
            created = Document.objects.bulk_create(docs_batch, ignore_conflicts=True)
        return len(created)
