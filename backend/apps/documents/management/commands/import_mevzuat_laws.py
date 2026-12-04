"""Import core Turkish legislation (Mevzuat) from mevzuat.gov.tr via the
existing MevzuatAdapter, or from HuggingFace parquet datasets as fallback.

Imports:
  - Anayasa (Constitution)
  - Türk Medeni Kanunu (TMK)
  - Türk Borçlar Kanunu (TBK)
  - Türk Ticaret Kanunu (TTK)
  - Türk Ceza Kanunu (TCK)
  - Ceza Muhakemesi Kanunu (CMK)
  - Hukuk Muhakemeleri Kanunu (HMK)
  - İş Kanunu (İşK)

Usage:
  python manage.py import_mevzuat_laws [--source hf|live] [--limit N]
"""

from __future__ import annotations

import os
import shutil
from typing import Optional

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType
from apps.search.text import compute_content_hash, normalize_turkish

# The eight core laws the user requested, in priority order.
CORE_LAWS = [
    'Anayasa',
    'Türk Medeni Kanunu',
    'Türk Borçlar Kanunu',
    'Türk Ticaret Kanunu',
    'Türk Ceza Kanunu',
    'Ceza Muhakemesi Kanunu',
    'Hukuk Muhakemeleri Kanunu',
    'İş Kanunu',
]

HF_REPO_ID = 'hasankursun/turkish-legislation-corpus'


class Command(BaseCommand):
    help = 'Import core Turkish legislation (Mevzuat) from mevzuat.gov.tr or HuggingFace'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source',
            choices=['hf', 'live'],
            default='live',
            help='Data source: hf (HuggingFace parquet) or live (mevzuat.gov.tr API)',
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
            default=100,
            help='Bulk insert batch size',
        )

    def handle(self, *args, **options):
        source = options['source']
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

        if source == 'hf':
            self._import_from_hf(mevzuat_src, limit, batch_size)
        else:
            self._import_from_live(mevzuat_src, limit, batch_size)

    # ---------------------------------------------------------------------
    # Live import via MevzuatAdapter (mevzuat.gov.tr)
    # ---------------------------------------------------------------------
    def _import_from_live(self, mevzuat_src: Source, limit: int, batch_size: int):
        from apps.search.adapters import MevzuatAdapter

        adapter = MevzuatAdapter()
        total_inserted = 0
        docs_batch: list[Document] = []

        for law_name in CORE_LAWS:
            if limit and total_inserted >= limit:
                break

            self.stdout.write(f'Searching mevzuat.gov.tr for: {law_name}')
            results = adapter.live_search(law_name, {}, limit=5)

            if not results:
                self.stdout.write(f'  No results for {law_name}')
                continue

            # Pick the best match: title should contain the law name (or a
            # substantial part of it). Skip if nothing reasonable matches.
            best = None
            for r in results:
                rt = r.title.lower()
                ln = law_name.lower()
                # Accept if law name is in title, or title starts with key words
                if ln in rt or any(w in rt for w in ln.split() if len(w) > 3):
                    best = r
                    break
            if not best:
                self.stdout.write(f'  No good match for {law_name} (closest: {results[0].title if results else "none"})')
                continue

            self.stdout.write(f'  Fetching: {best.title} ({best.external_id})')
            raw = adapter.fetch_document(best.external_id, metadata=best.metadata)
            if not raw or not raw.full_text:
                self.stdout.write(f'  Skipped (no text): {best.title}')
                continue

            doc = Document(
                source=mevzuat_src,
                external_id=best.external_id[:120],
                url=raw.url or '',
                title=raw.title or best.title or law_name,
                doc_type=Document.DocType.LEGISLATION,
                norm_type=raw.norm_type or best.metadata.get('norm_type', 'Kanunlar'),
                full_text=raw.full_text,
                content_hash=compute_content_hash(raw.full_text),
                normalized_text=normalize_turkish(
                    f'{(raw.title or best.title or law_name)} {raw.full_text}'
                ),
            )
            docs_batch.append(doc)

            if len(docs_batch) >= batch_size:
                total_inserted += self._bulk_create(docs_batch)
                docs_batch.clear()
                self.stdout.write(f'  Imported {total_inserted} laws so far...')

        if docs_batch:
            total_inserted += self._bulk_create(docs_batch)

        self.stdout.write(
            self.style.SUCCESS(f'Done. Imported {total_inserted} legislation documents.')
        )

    # ---------------------------------------------------------------------
    # HuggingFace import (parquet fallback)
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
        docs_batch: list[Document] = []
        wanted = set(l.lower() for l in CORE_LAWS)

        for rel_path in parquet_files:
            if limit and total_inserted >= limit:
                break
            local_path = hf_hub_download(HF_REPO_ID, rel_path, repo_type='dataset')
            try:
                pf = pq.ParquetFile(local_path)
                for record_batch in pf.iter_batches(batch_size=batch_size):
                    rows = record_batch.to_pylist()
                    for row in rows:
                        if limit and total_inserted >= limit:
                            break
                        title = str(row.get('title', '') or row.get('baslik', '') or '')
                        text = str(row.get('text', '') or row.get('metin', '') or '')
                        ext_id = str(
                            row.get('external_id', '') or row.get('id', '') or row.get('no', '')
                        ).strip()
                        if not text or not ext_id:
                            continue
                        # Only keep the core laws we want
                        if not any(w in title.lower() for w in wanted):
                            continue
                        doc = Document(
                            source=mevzuat_src,
                            external_id=ext_id[:120],
                            url=str(row.get('url', '') or ''),
                            title=title or ext_id,
                            doc_type=Document.DocType.LEGISLATION,
                            norm_type=str(row.get('norm_type', 'Kanunlar') or 'Kanunlar'),
                            full_text=text,
                            content_hash=compute_content_hash(text),
                            normalized_text=normalize_turkish(f'{title} {text}'),
                        )
                        docs_batch.append(doc)
                        if len(docs_batch) >= batch_size:
                            created = self._bulk_create(docs_batch)
                            total_inserted += len(created)
                            docs_batch.clear()
            finally:
                if os.path.exists(local_path):
                    try:
                        os.remove(local_path)
                    except OSError:
                        pass

        if docs_batch:
            created = self._bulk_create(docs_batch)
            total_inserted += len(created)

        self.stdout.write(
            self.style.SUCCESS(f'Done. Imported {total_inserted} legislation documents.')
        )

    # ---------------------------------------------------------------------
    def _bulk_create(self, docs_batch: list[Document]) -> int:
        with transaction.atomic():
            created = Document.objects.bulk_create(docs_batch, ignore_conflicts=True)
        return len(created)
