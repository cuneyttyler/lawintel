"""Import court decisions from Gyrevortex/turkish-court-decisions on Hugging Face,
mapping structured parquet fields (source, document_id, court, esas_no,
karar_no, karar_tarihi, text, raw_sha256) directly to Document columns.
"""

from datetime import date
import os
import shutil
from urllib.parse import urlsplit

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType
from apps.search.text import compute_content_hash, normalize_turkish

REPO_ID = 'Gyrevortex/turkish-court-decisions'

# Map HF dataset `source` column -> LawIntel Source key + display name.
SOURCE_MAP = {
    'yargitay': ('tr-yargitay', 'Yargıtay', 'https://karararama.yargitay.gov.tr'),
    'danistay': ('tr-danistay', 'Danıştay', 'https://karararama.danistay.gov.tr'),
    'emsal': ('tr-emsal', 'UYAP Emsal', 'https://emsal.uyap.gov.tr'),
    'aym_norm': ('tr-aym', 'Anayasa Mahkemesi', 'https://normkararlarbilgibankasi.anayasa.gov.tr'),
    'aym_bb': ('tr-aym', 'Anayasa Mahkemesi', 'https://kararlarbilgibankasi.anayasa.gov.tr'),
}

SOURCE_PREFIX = {
    'yargitay': 'Yargıtay',
    'danistay': 'Danıştay',
    'emsal': 'UYAP Emsal',
    'aym_norm': 'AYM Norm Denetimi',
    'aym_bb': 'AYM Bireysel Başvuru',
}


def _parse_iso_date(val) -> date | None:
    if not val:
        return None
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _build_title(src_name: str, court: str, esas_no: str, karar_no: str) -> str:
    prefix = SOURCE_PREFIX.get(src_name, src_name)
    parts = [prefix]
    if court:
        parts.append(court.strip())
    nums = ' '.join(filter(None, [esas_no and f'E.{esas_no}', karar_no and f'K.{karar_no}']))
    if nums:
        parts.append(nums)
    return ' '.join(parts)[:500]


def _ensure_sources() -> dict[str, Source]:
    tr, _ = Country.objects.get_or_create(
        code='TR',
        defaults={'name': 'Türkiye', 'locale': 'tr-TR'},
    )
    st, _ = SourceType.objects.get_or_create(
        key='court_decision',
        defaults={'name': 'Yargı Kararları'},
    )
    out: dict[str, Source] = {}
    for hf_src, (key, name, base_url) in SOURCE_MAP.items():
        obj, _ = Source.objects.get_or_create(
            key=key,
            defaults={
                'country': tr,
                'source_type': st,
                'name': name,
                'base_url': base_url,
                'is_active': True,
            },
        )
        out[hf_src] = obj
    return out


class Command(BaseCommand):
    help = 'Import Turkish court decisions from HuggingFace Gyrevortex/turkish-court-decisions'

    def add_arguments(self, parser):
        parser.add_argument(
            '--splits',
            nargs='+',
            default=['aym_norm', 'aym_bb', 'danistay'],
            help='Dataset configs/sources to import (yargitay, danistay, emsal, aym_norm, aym_bb)',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=10000,
            help='Maximum total documents to import (0 = unlimited)',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=500,
            help='Bulk insert batch size',
        )

    def handle(self, *args, **options):
        import gc
        import pyarrow as pa
        import pyarrow.parquet as pq
        from huggingface_hub import HfApi, hf_hub_download

        splits = options['splits']
        limit = options['limit']
        batch_size = options['batch_size']

        sources = _ensure_sources()
        api = HfApi()
        files = api.list_repo_files(REPO_ID, repo_type='dataset')

        parquet_files = [
            f for f in sorted(files)
            if f.endswith('.parquet') and any(f.startswith(f'data/{s}/') for s in splits)
        ]
        if not parquet_files:
            self.stderr.write(f'No parquet files found for splits: {splits}')
            return

        total_inserted = 0
        total_skipped = 0
        batch_count = 0
        min_free_bytes = 2 * 1024 * 1024 * 1024  # keep at least 2 GiB free for Postgres/WAL

        # --- Efficiency: bulk-load session tuning -------------------------
        # Rebuildable import: don't wait for WAL fsync per commit. Session-only;
        # restored below; auto-restored on disconnect. Re-runnable safely
        # (bulk_create ignore_conflicts + per-batch `existing` dedup).
        with connection.cursor() as cur:
            cur.execute("SET synchronous_commit = OFF")

        for rel_path in parquet_files:
            if limit and total_inserted >= limit:
                break
            if shutil.disk_usage('/').free < min_free_bytes:
                self.stderr.write('Stopping import: less than 2 GiB free disk remaining.')
                break
            self.stdout.write(f'Downloading {rel_path}...')
            local_path = hf_hub_download(REPO_ID, rel_path, repo_type='dataset')
            try:
                pf = pq.ParquetFile(local_path)

                for record_batch in pf.iter_batches(
                    batch_size=batch_size,
                    columns=['id', 'source', 'document_id', 'court', 'esas_no', 'karar_no', 'karar_tarihi', 'text', 'raw_sha256'],
                ):
                    if limit and total_inserted >= limit:
                        break
                    if shutil.disk_usage('/').free < min_free_bytes:
                        self.stderr.write('Stopping import: less than 2 GiB free disk remaining.')
                        break
                    rows = record_batch.to_pylist()
                    docs_batch: list[Document] = []

                    # Skip records already imported: one query per read batch,
                    # before the costly text normalisation below.
                    ids_by_source: dict[int, set[str]] = {}
                    for row in rows:
                        s_obj = sources.get((row.get('source') or '').strip())
                        e_id = str(row.get('document_id') or row.get('id') or '').strip()[:120]
                        if s_obj and e_id:
                            ids_by_source.setdefault(s_obj.pk, set()).add(e_id)
                    existing: set[tuple[int, str]] = set()
                    for s_pk, id_set in ids_by_source.items():
                        existing.update(
                            (s_pk, e)
                            for e in Document.objects.filter(source_id=s_pk, external_id__in=id_set)
                            .values_list('external_id', flat=True)
                        )

                    for row in rows:
                        if limit and total_inserted + len(docs_batch) >= limit:
                            break
                        hf_src = (row.get('source') or '').strip()
                        src_obj = sources.get(hf_src)
                        text = (row.get('text') or '').strip()
                        ext_id = str(row.get('document_id') or row.get('id') or '').strip()
                        if not src_obj or not text or not ext_id:
                            continue
                        if (src_obj.pk, ext_id[:120]) in existing:
                            total_skipped += 1
                            continue

                        court = (row.get('court') or '').strip()[:200]
                        esas_no = (row.get('esas_no') or '').strip()[:60]
                        karar_no = (row.get('karar_no') or '').strip()[:60]
                        decision_date = _parse_iso_date(row.get('karar_tarihi'))
                        title = _build_title(hf_src, court, esas_no, karar_no)
                        chash = (row.get('raw_sha256') or '').strip()[:64] or compute_content_hash(text)

                        docs_batch.append(Document(
                            source=src_obj,
                            external_id=ext_id[:120],
                            url='',
                            title=title,
                            doc_type=Document.DocType.DECISION,
                            court_chamber=court,
                            decision_date=decision_date,
                            esas_no=esas_no,
                            karar_no=karar_no,
                            finality='',
                            full_text=text,
                            content_hash=chash,
                            normalized_text=normalize_turkish(f'{title}\n{text}'),
                        ))

                        if len(docs_batch) >= batch_size:
                            with transaction.atomic():
                                created = Document.objects.bulk_create(docs_batch, ignore_conflicts=True)
                            total_inserted += len(created)
                            docs_batch.clear()
                            batch_count += 1
                            if batch_count % 20 == 0:
                                pa.default_memory_pool().release_unused()
                                gc.collect()
                            self.stdout.write(f'Imported {total_inserted} decisions...')

                    if docs_batch:
                        with transaction.atomic():
                            created = Document.objects.bulk_create(docs_batch, ignore_conflicts=True)
                        total_inserted += len(created)
                        docs_batch.clear()
                        pa.default_memory_pool().release_unused()
                        gc.collect()
            finally:
                # Always free disk space after each parquet shard.
                try:
                    if os.path.exists(local_path):
                        os.remove(local_path)
                except OSError:
                    pass

        # --- Efficiency: restore + refresh stats --------------------------
        with connection.cursor() as cur:
            cur.execute("SET synchronous_commit = ON")
            cur.execute("ANALYZE documents_document")

        self.stdout.write(self.style.SUCCESS(
            f'Done. Imported {total_inserted} decisions, skipped {total_skipped} already present.'
        ))
