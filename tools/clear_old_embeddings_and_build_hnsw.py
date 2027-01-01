"""Clear non-file vectors outside the six explicitly selected Qwen parts.

This targets only IDs in part_00000.npz through part_00005.npz for preservation.
Use --apply to perform the database update; --build-index optionally builds the
partial HNSW index after the cleanup.
"""

import argparse
import importlib.util
import time
from pathlib import Path

import numpy as np
import psycopg2
from psycopg2.extras import execute_values

ROOT = Path(__file__).resolve().parents[1]
CONSUMER_PATH = ROOT / 'tools' / 'import_embeddings_from_files.py'
SPEC = importlib.util.spec_from_file_location('embedding_consumer', CONSUMER_PATH)
consumer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(consumer)

FILE_NAMES = [f'part_{number:05d}.npz' for number in range(6)]
INDEX_NAME = 'documents_document_embedding_hnsw_partial'


def collect_file_ids(directory):
    all_ids = set()
    for name in FILE_NAMES:
        path = directory / name
        if not path.is_file():
            raise FileNotFoundError(f'Required file not found: {path}')
        with np.load(path, allow_pickle=False) as data:
            ids = np.asarray(data['ids']).astype(str)
        if ids.ndim != 1:
            raise ValueError(f'{name}: expected ids array shape (N,), got {ids.shape}')
        if len(set(ids.tolist())) != len(ids):
            raise ValueError(f'{name}: duplicate document IDs')
        all_ids.update(ids.tolist())
        print(f'{name}: {len(ids):,} IDs', flush=True)
    return all_ids


def clear_outside_file_ids(ids, apply):
    conn = consumer.connect_db()
    try:
        cur = conn.cursor()
        cur.execute('CREATE TEMP TABLE file_vector_ids (id uuid PRIMARY KEY) ON COMMIT PRESERVE ROWS')
        rows = [(doc_id,) for doc_id in ids]
        for start in range(0, len(rows), 5000):
            execute_values(
                cur,
                'INSERT INTO file_vector_ids (id) VALUES %s ON CONFLICT (id) DO NOTHING',
                rows[start:start + 5000],
                page_size=5000,
            )
        cur.execute('ANALYZE file_vector_ids')
        conn.commit()
        print(f'Staged {len(ids):,} IDs from part_00000 through part_00005.', flush=True)
        if not apply:
            print('Dry-run only; no database rows changed. Re-run with --apply to clear.')
            return

        print('Starting one filtered UPDATE of non-null embeddings outside the staged IDs...', flush=True)
        started = time.time()
        cur.execute('''
            UPDATE documents_document d
            SET embedding = NULL
            WHERE d.embedding IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM file_vector_ids f WHERE f.id = d.id
              )
        ''')
        cleared = cur.rowcount
        conn.commit()
        print(f'Cleared {cleared:,} non-null embeddings outside the six file ID sets in {time.time() - started:.1f}s.', flush=True)
        cur.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def build_partial_hnsw():
    conn = consumer.connect_db()
    conn.autocommit = True
    try:
        cur = conn.cursor()
        cur.execute("SET maintenance_work_mem = '512MB'")
        cur.execute('''
            SELECT i.indisvalid, pg_get_indexdef(i.indexrelid)
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            WHERE c.relname = %s
        ''', (INDEX_NAME,))
        existing = cur.fetchone()
        if existing and existing[0]:
            print(f'Partial HNSW index already valid: {INDEX_NAME}')
            return
        if existing:
            cur.execute(f'DROP INDEX CONCURRENTLY IF EXISTS "{INDEX_NAME}"')
            print('Dropped an invalid partial HNSW index before rebuilding.')

        started = time.time()
        print('Building partial HNSW index concurrently...', flush=True)
        cur.execute(f'''
            CREATE INDEX CONCURRENTLY "{INDEX_NAME}"
            ON documents_document
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
            WHERE embedding IS NOT NULL
        ''')
        print(f'Partial HNSW index built in {time.time() - started:.1f}s: {INDEX_NAME}', flush=True)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='Preserve vectors in six selected files and clear all other vectors.')
    parser.add_argument('--apply', action='store_true', help='Perform the clearing update.')
    parser.add_argument('--build-index', action='store_true', help='Build the partial HNSW index after clearing.')
    parser.add_argument('--directory', type=Path, default=consumer.SRC)
    args = parser.parse_args()

    ids = collect_file_ids(args.directory)
    print(f'Preserving exactly {len(ids):,} unique IDs from part_00000 through part_00005.')
    clear_outside_file_ids(ids, apply=args.apply)
    if args.apply and args.build_index:
        build_partial_hnsw()


if __name__ == '__main__':
    main()
