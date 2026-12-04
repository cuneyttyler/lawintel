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
        from apps.search.adapters import CrawlUnit, MevzuatAdapter

        adapter = MevzuatAdapter()
        # Strict matching phrases: each law must have ALL its phrases in the title
        # to be considered a match. This avoids false matches on common words
        # like "Kanun" which appears in almost every law title.
        LAW_MATCH_PHRASES = {
            'Anayasa': ['Anayasa'],
            'Türk Medeni Kanunu': ['Medeni Kanunu'],
            'Türk Borçlar Kanunu': ['Borçlar Kanunu'],
            'Türk Ticaret Kanunu': ['Ticaret Kanunu'],
            'Türk Ceza Kanunu': ['Ceza Kanunu'],
            'Ceza Muhakemesi Kanunu': ['Ceza Muhakemesi Kanunu'],
            'Hukuk Muhakemeleri Kanunu': ['Hukuk Muhakemeleri Kanunu'],
            'İş Kanunu': ['İş Kanunu'],
        }
        found: dict[str, bool] = {name: False for name in CORE_LAWS}
        total_inserted = 0
        docs_batch: list[Document] = []

        # mevzuat.gov.tr norm_type code 1 = Kanunlar (laws)
        unit = CrawlUnit(kind='norm_type', value='1')
        page = 0
        page_size = 100

        while True:
            if limit and total_inserted >= limit:
                break
            if all(found.values()):
                self.stdout.write('All target laws found.')
                break

            self.stdout.write(f'Listing laws page {page + 1}...')
            list_page = adapter.list_page(unit, page, page_size)
            if not list_page.stubs:
                break

            for stub in list_page.stubs:
                title_lower = stub.title.lower()
                matched_law = None
                for law_name in CORE_LAWS:
                    if found[law_name]:
                        continue
                    phrases = LAW_MATCH_PHRASES.get(law_name, [law_name])
                    # All phrases must appear in the title (case-insensitive)
                    if all(p.lower() in title_lower for p in phrases):
                        matched_law = law_name
                        break
                if not matched_law:
                    continue

                self.stdout.write(f'  Fetching: {stub.title} ({stub.external_id})')
                raw = adapter.fetch_document(
                    stub.external_id, metadata=stub.metadata
                )
                if not raw or not raw.full_text:
                    self.stdout.write(f'  Skipped (no text): {stub.title}')
                    continue

                found[matched_law] = True
                doc = Document(
                    source=mevzuat_src,
                    external_id=stub.external_id[:120],
                    url=raw.url or '',
                    title=raw.title or stub.title or matched_law,
                    doc_type=Document.DocType.LEGISLATION,
                    norm_type=raw.norm_type or stub.metadata.get('norm_type', 'Kanunlar'),
                    full_text=raw.full_text,
                    content_hash=compute_content_hash(raw.full_text),
                    normalized_text=normalize_turkish(
                        f'{(raw.title or stub.title or matched_law)} {raw.full_text}'
                    ),
                )
                docs_batch.append(doc)

                if len(docs_batch) >= batch_size:
                    total_inserted += self._bulk_create(docs_batch)
                    docs_batch.clear()
                    self.stdout.write(f'  Imported {total_inserted} laws so far...')

            if not list_page.has_more:
                break
            page += 1

        if docs_batch:
            total_inserted += self._bulk_create(docs_batch)

        not_found = [name for name, ok in found.items() if not ok]
        if not_found:
            self.stdout.write(
                self.style.WARNING(f'Not found: {", ".join(not_found)}')
            )

        self.stdout.write(
            self.style.SUCCESS(f'Done. Imported {total_inserted} legislation documents.')
        )

    # ---------------------------------------------------------------------
    # HuggingFace import (parquet fallback / primary for missing laws)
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
        wanted_phrases = {
            'Anayasa': ['Anayasa'],
            'Türk Medeni Kanunu': ['Medeni Kanunu'],
            'Türk Borçlar Kanunu': ['Borçlar Kanunu'],
            'Türk Ticaret Kanunu': ['Ticaret Kanunu'],
            'Türk Ceza Kanunu': ['Ceza Kanunu'],
            'Ceza Muhakemesi Kanunu': ['Ceza Muhakemesi Kanunu'],
            'Hukuk Muhakemeleri Kanunu': ['Hukuk Muhakemeleri Kanunu'],
            'İş Kanunu': ['İş Kanunu'],
        }
        found: dict[str, bool] = {name: False for name in CORE_LAWS}

        for rel_path in parquet_files:
            if limit and total_inserted >= limit:
                break
            if all(found.values()):
                self.stdout.write('All target laws found.')
                break
            local_path = hf_hub_download(HF_REPO_ID, rel_path, repo_type='dataset')
            try:
                pf = pq.ParquetFile(local_path)
                for record_batch in pf.iter_batches(batch_size=batch_size):
                    if limit and total_inserted >= limit:
                        break
                    if all(found.values()):
                        break
                    rows = record_batch.to_pylist()
                    for row in rows:
                        if limit and total_inserted >= limit:
                            break
                        if all(found.values()):
                            break
                        title = str(row.get('title', '') or row.get('baslik', '') or '')
                        text = str(row.get('text', '') or row.get('metin', '') or '')
                        ext_id = str(
                            row.get('external_id', '') or row.get('id', '') or row.get('no', '')
                        ).strip()
                        if not text or not ext_id:
                            continue
                        title_lower = title.lower()
                        matched_law = None
                        for law_name in CORE_LAWS:
                            if found[law_name]:
                                continue
                            phrases = wanted_phrases.get(law_name, [law_name])
                            if all(p.lower() in title_lower for p in phrases):
                                matched_law = law_name
                                break
                        if not matched_law:
                            continue
                        found[matched_law] = True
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

        not_found = [name for name, ok in found.items() if not ok]
        if not_found:
            self.stdout.write(
                self.style.WARNING(f'Not found: {", ".join(not_found)}')
            )

        self.stdout.write(
            self.style.SUCCESS(f'Done. Imported {total_inserted} legislation documents.')
        )

    # ---------------------------------------------------------------------
    def _bulk_create(self, docs_batch: list[Document]) -> int:
        with transaction.atomic():
            created = Document.objects.bulk_create(docs_batch, ignore_conflicts=True)
        return len(created)
