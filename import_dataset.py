#!/usr/bin/env python3
"""
Import Turkish Court Decisions dataset from Hugging Face into Django database.

Dataset: Gyrevortex/turkish-court-decisions (mirror of hamzabagirsakci/turkish-court-decisions)
Schema: id, source, document_id, court, esas_no, karar_no, karar_tarihi, year, month, text, text_len, masked_count, raw_sha256

Maps to:
- Document.source: via source key (tr-yargitay, tr-danistay, tr-emsal, tr-aym)
- Document.external_id: document_id
- Document.title: constructed from court, esas_no, karar_no
- Document.full_text: text
- Document.court_chamber: court
- Document.decision_date: karar_tarihi
- Document.esas_no: esas_no
- Document.karar_no: karar_no
- Document.content_hash: raw_sha256 (or computed from text)
- Document.normalized_text: auto-computed on save
"""

import os
import sys
import argparse
from datetime import date
from django.db import transaction

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')
import django
django.setup()

from apps.documents.models import Document
from apps.jurisdictions.models import Source, Country, SourceType

# Source mapping from dataset source to our Source keys
SOURCE_MAP = {
    'yargitay': 'tr-yargitay',
    'danistay': 'tr-danistay',
    'emsal': 'tr-emsal',
    'aym_norm': 'tr-aym',
    'aym_bb': 'tr-aym',
}

# Doc type mapping
DOC_TYPE_MAP = {
    'yargitay': 'decision',
    'danistay': 'decision',
    'emsal': 'decision',
    'aym_norm': 'decision',
    'aym_bb': 'decision',
}


def get_or_create_sources():
    """Ensure all required sources exist in database."""
    # Get or create country
    tr_country, _ = Country.objects.get_or_create(
        code='TR',
        defaults={'name': 'Türkiye', 'locale': 'tr-TR'}
    )
    
    # Get or create source types
    decision_type, _ = SourceType.objects.get_or_create(
        key='court_decision',
        defaults={'name': 'Mahkeme Kararı'}
    )
    
    legislation_type, _ = SourceType.objects.get_or_create(
        key='legislation',
        defaults={'name': 'Mevzuat'}
    )
    
    sources = {}
    for ds_source, source_key in SOURCE_MAP.items():
        source, created = Source.objects.get_or_create(
            key=source_key,
            defaults={
                'country': tr_country,
                'source_type': decision_type,
                'name': source_key.replace('tr-', '').title(),
                'is_active': True,
            }
        )
        sources[ds_source] = source
        if created:
            print(f"Created source: {source_key}")
    
    return sources


def construct_title(court: str, esas_no: str, karar_no: str) -> str:
    """Construct title from court and case numbers."""
    parts = []
    if court:
        parts.append(court)
    if esas_no:
        parts.append(f"E.{esas_no}")
    if karar_no:
        parts.append(f"K.{karar_no}")
    return " ".join(parts) if parts else "İsimsiz Karar"


def import_dataset(source_filter=None, limit=None, batch_size=1000, dry_run=False):
    """Import dataset from Hugging Face."""
    try:
        from datasets import load_dataset
    except ImportError:
        print("Installing datasets library...")
        import subprocess
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'datasets'])
        from datasets import load_dataset
    
    print("Loading dataset from Hugging Face...")
    
    # Load dataset with streaming to avoid downloading all at once, with retries
    import time
    max_retries = 5
    for attempt in range(max_retries):
        try:
            ds = load_dataset("Gyrevortex/turkish-court-decisions", split="train", streaming=True)
            break
        except Exception as e:
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                print(f"Dataset load failed (attempt {attempt+1}/{max_retries}): {e}. Retrying in {wait}s...")
                time.sleep(wait)
            else:
                raise
    
    sources = get_or_create_sources()
    
    imported = 0
    skipped = 0
    errors = 0
    
    batch = []
    
    for row in ds:
        # Apply source filter
        ds_source = row.get('source')
        if source_filter and ds_source != source_filter:
            continue
        
        if ds_source not in SOURCE_MAP:
            print(f"Unknown source: {ds_source}, skipping")
            skipped += 1
            continue
        
        source = sources[ds_source]
        doc_type = DOC_TYPE_MAP.get(ds_source, 'decision')
        
        # Extract fields
        external_id = str(row.get('document_id', '')).strip()[:64]
        if not external_id:
            skipped += 1
            continue
        
        court = str(row.get('court', '')).strip()
        esas_no = str(row.get('esas_no', '')).strip() if row.get('esas_no') else ''
        karar_no = str(row.get('karar_no', '')).strip() if row.get('karar_no') else ''
        karar_tarihi_str = str(row.get('karar_tarihi', '')).strip() if row.get('karar_tarihi') else ''
        text = str(row.get('text', '')).strip()
        raw_sha256 = str(row.get('raw_sha256', '')).strip() if row.get('raw_sha256') else ''
        
        if not text:
            skipped += 1
            continue
        
        # Parse date
        decision_date = None
        if karar_tarihi_str:
            try:
                decision_date = date.fromisoformat(karar_tarihi_str.split('T')[0])
            except ValueError:
                pass
        
        title = construct_title(court, esas_no, karar_no)
        
        # URL construction
        url = ""
        if ds_source == 'yargitay':
            url = f"https://karararama.yargitay.gov.tr/karar/{external_id}"
        elif ds_source == 'danistay':
            url = f"https://karararama.danistay.gov.tr/getDokuman?id={external_id}"
        elif ds_source == 'emsal':
            url = f"https://emsal.uyap.gov.tr/karar/{external_id}"
        elif ds_source in ('aym_norm', 'aym_bb'):
            url = f"https://kararlarbilgibankasi.anayasa.gov.tr/BB/{external_id}"
        
        if dry_run:
            imported += 1
            if imported % 1000 == 0:
                print(f"Would import: {imported} (latest: {title[:80]})")
            if limit and imported >= limit:
                break
            continue
        
        # Check if already exists (unique_together on source, external_id)
        if Document.objects.filter(source=source, external_id=external_id).exists():
            skipped += 1
            continue
        
        doc = Document(
            source=source,
            external_id=external_id,
            url=url,
            title=title,
            doc_type=doc_type,
            court_chamber=court,
            decision_date=decision_date,
            esas_no=esas_no,
            karar_no=karar_no,
            full_text=text,
            content_hash=raw_sha256 if raw_sha256 else "",  # Will be computed on save if empty
        )
        
        batch.append(doc)
        
        if len(batch) >= batch_size:
            try:
                with transaction.atomic():
                    Document.objects.bulk_create(batch, ignore_conflicts=True)
                imported += len(batch)
                print(f"Imported batch: {imported} total")
                batch = []
            except Exception as e:
                print(f"Batch error: {e}")
                errors += len(batch)
                batch = []
        
        if limit and imported >= limit:
            break
    
    # Flush remaining batch
    if batch and not dry_run:
        try:
            with transaction.atomic():
                Document.objects.bulk_create(batch, ignore_conflicts=True)
            imported += len(batch)
        except Exception as e:
            print(f"Final batch error: {e}")
            errors += len(batch)
    
    print(f"\n=== Import Complete ===")
    print(f"Imported: {imported}")
    print(f"Skipped (duplicates/empty): {skipped}")
    print(f"Errors: {errors}")
    
    return imported, skipped, errors


def main():
    parser = argparse.ArgumentParser(description='Import Turkish Court Decisions dataset')
    parser.add_argument('--source', type=str, help='Filter by source (yargitay, danistay, emsal, aym_norm, aym_bb)')
    parser.add_argument('--limit', type=int, help='Limit number of documents to import')
    parser.add_argument('--batch-size', type=int, default=1000, help='Batch size for bulk insert')
    parser.add_argument('--dry-run', action='store_true', help='Do not actually import, just count')
    
    args = parser.parse_args()
    
    import_dataset(
        source_filter=args.source,
        limit=args.limit,
        batch_size=args.batch_size,
        dry_run=args.dry_run
    )


if __name__ == '__main__':
    main()