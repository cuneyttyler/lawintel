#!/usr/bin/env python3
"""
Direct data import script for Turkish Court Decisions dataset.
Run inside container: docker exec --user root -e PYTHONPATH=/app deploy-web-1 python /app/import_data.py
No import limit - imports ALL data from Hugging Face.
"""

import os
import sys
import django
import subprocess
from datetime import date

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')
django.setup()

from django.db import transaction
from apps.documents.models import Document
from apps.jurisdictions.models import Source, Country, SourceType
import pandas as pd

# Configuration
SOURCE_MAP = {
    'yargitay': 'tr-yargitay',
    'danistay': 'tr-danistay',
    'emsal': 'tr-emsal',
    'aym_norm': 'tr-aym',
    'aym_bb': 'tr-aym',
}

DOC_TYPE_MAP = {
    'yargitay': 'decision',
    'danistay': 'decision',
    'emsal': 'decision',
    'aym_norm': 'decision',
    'aym_bb': 'decision',
}

# Number of parquet shards per source
SHARD_COUNTS = {
    'yargitay': 17,
    'danistay': 2,
    'emsal': 9,
    'aym_norm': 1,
    'aym_bb': 1,
}

# No import limit - import ALL data
IMPORT_LIMIT = None  # None = import everything

BASE_URL = "https://huggingface.co/datasets/Gyrevortex/turkish-court-decisions/resolve/main"

def construct_title(court, esas_no, karar_no):
    parts = []
    if court: parts.append(court)
    if esas_no: parts.append(f"E.{esas_no}")
    if karar_no: parts.append(f"K.{karar_no}")
    return " ".join(parts) if parts else "İsimsiz Karar"

def get_or_create_sources():
    tr_country, _ = Country.objects.get_or_create(
        code='TR', defaults={'name': 'Türkiye', 'locale': 'tr-TR'}
    )
    decision_type, _ = SourceType.objects.get_or_create(
        key='court_decision', defaults={'name': 'Mahkeme Kararı'}
    )
    
    sources = {}
    for ds_source, source_key in SOURCE_MAP.items():
        source, _ = Source.objects.get_or_create(
            key=source_key,
            defaults={
                'country': tr_country,
                'source_type': decision_type,
                'name': source_key.replace('tr-', '').title(),
                'is_active': True
            }
        )
        sources[ds_source] = source
    return sources

def download_file(url, dest_path, max_retries=5):
    """Download a file using curl with retries."""
    import time
    for attempt in range(max_retries):
        try:
            result = subprocess.run(
                ['curl', '-L', '-s', '-o', dest_path, url],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode == 0 and os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
                return True
        except Exception as e:
            pass
        wait = 2 ** attempt
        print(f"  Download attempt {attempt+1} failed, retrying in {wait}s...")
        time.sleep(wait)
    return False

def import_source(ds_source, sources, limit=None):
    source = sources[ds_source]
    doc_type = DOC_TYPE_MAP[ds_source]
    num_shards = SHARD_COUNTS.get(ds_source, 1)
    
    print(f"Downloading and importing {ds_source} ({num_shards} shards)...")
    
    imported = 0
    skipped = 0
    errors = 0
    total_imported = 0
    
    for shard_idx in range(num_shards):
        shard_name = f"train-{shard_idx:05d}-of-{num_shards:05d}.parquet"
        url = f"{BASE_URL}/data/{ds_source}/{shard_name}"
        local_path = f"/tmp/{ds_source}_{shard_name}"
        
        print(f"  Downloading shard {shard_idx+1}/{num_shards}: {shard_name}")
        
        if not download_file(url, local_path):
            print(f"  Failed to download {shard_name} after retries")
            continue
        
        try:
            df = pd.read_parquet(local_path)
        except Exception as e:
            print(f"  Failed to read {shard_name}: {e}")
            try:
                os.remove(local_path)
            except:
                pass
            continue
        
        batch = []
        for _, row in df.iterrows():
            if limit and imported >= limit:
                break
            
            external_id = str(row.get('document_id', '')).strip()[:64]
            if not external_id:
                skipped += 1
                continue
            
            if Document.objects.filter(source=source, external_id=external_id).exists():
                skipped += 1
                continue
            
            text = str(row.get('text', '')).strip()
            if not text:
                skipped += 1
                continue
            
            esas_no = str(row.get('esas_no', '')).strip() if row.get('esas_no') else ''
            karar_no = str(row.get('karar_no', '')).strip() if row.get('karar_no') else ''
            karar_tarihi = str(row.get('karar_tarihi', '')).strip() if row.get('karar_tarihi') else ''
            
            decision_date = None
            if karar_tarihi:
                try:
                    decision_date = date.fromisoformat(karar_tarihi.split('T')[0])
                except ValueError:
                    pass
            
            court = str(row.get('court', '')).strip()
            title = construct_title(court, esas_no, karar_no)
            
            doc = Document(
                source=source,
                external_id=external_id,
                url="",
                title=title,
                doc_type=doc_type,
                court_chamber=court,
                decision_date=decision_date,
                esas_no=esas_no,
                karar_no=karar_no,
                full_text=text,
            )
            batch.append(doc)
            imported += 1
            total_imported += 1
        
        if batch:
            try:
                with transaction.atomic():
                    Document.objects.bulk_create(batch, ignore_conflicts=True)
            except Exception as e:
                print(f"  Batch error: {e}")
                errors += len(batch)
        
        print(f"  Shard {shard_idx+1}/{num_shards}: {len(batch)} docs (total: {total_imported})")
        
        # Free memory
        try:
            del df
        except:
            pass
        try:
            del batch
        except:
            pass
        try:
            os.remove(local_path)
        except:
            pass
        
        if limit and imported >= limit:
            break
    
    print(f"{ds_source}: Total imported {total_imported}, skipped {skipped}, errors {errors}")
    return total_imported

def main():
    import argparse
    parser = argparse.ArgumentParser(description='Import Turkish Court Decisions')
    parser.add_argument('--source', type=str, help='Specific source (yargitay, danistay, emsal, aym_norm, aym_bb)')
    parser.add_argument('--limit', type=int, help='Max documents per source (default: no limit)')
    parser.add_argument('--all', action='store_true', help='Import all sources')
    args = parser.parse_args()
    
    print("Setting up sources...")
    sources = get_or_create_sources()
    
    if args.source:
        if args.source in SOURCE_MAP:
            sources_to_import = [args.source]
        else:
            print(f"Unknown source: {args.source}")
            print(f"Available: {', '.join(SOURCE_MAP.keys())}")
            return 1
    else:
        sources_to_import = list(SOURCE_MAP.keys())
    
    total_imported = 0
    for ds_source in sources_to_import:
        print(f"\n{'='*60}")
        print(f"Importing {ds_source.upper()}...")
        print(f"{'='*60}")
        n = import_source(ds_source, sources, limit=args.limit)
        total_imported += n
        print(f"{ds_source}: Imported {n} documents")
    
    print(f"\n{'='*60}")
    print(f"TOTAL IMPORTED: {total_imported}")
    print(f"{'='*60}")
    return 0

if __name__ == '__main__':
    sys.exit(main())