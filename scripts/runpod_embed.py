"""Bulk-embed Gyrevortex/turkish-court-decisions with BAAI/bge-m3 on a RunPod GPU pod.

Outputs compressed Parquet shards (document external_id, source, chunk_index,
text, embedding[1024]) or writes directly to PostgreSQL via --db-url.

Usage on RunPod (1x RTX 4090 / A100):
    pip install -q sentence-transformers pyarrow huggingface_hub psycopg[binary]
    python runpod_embed.py --splits aym_norm aym_bb danistay --out-dir /workspace/vectors
"""

import argparse
from pathlib import Path
import time

from huggingface_hub import HfApi, hf_hub_download
import pyarrow as pa
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer
import torch

REPO_ID = 'Gyrevortex/turkish-court-decisions'
MODEL_NAME = 'BAAI/bge-m3'

SOURCE_MAP = {
    'yargitay': 'tr-yargitay',
    'danistay': 'tr-danistay',
    'emsal': 'tr-emsal',
    'aym_norm': 'tr-aym',
    'aym_bb': 'tr-aym',
}

SOURCE_PREFIX = {
    'yargitay': 'Yargıtay',
    'danistay': 'Danıştay',
    'emsal': 'UYAP Emsal',
    'aym_norm': 'AYM Norm Denetimi',
    'aym_bb': 'AYM Bireysel Başvuru',
}


def build_title(src: str, court: str, esas_no: str, karar_no: str) -> str:
    parts = [SOURCE_PREFIX.get(src, src)]
    if court:
        parts.append(court.strip())
    nums = ' '.join(filter(None, [esas_no and f'E.{esas_no}', karar_no and f'K.{karar_no}']))
    if nums:
        parts.append(nums)
    return ' '.join(parts)[:500]


def chunk_document(title: str, full_text: str, chunk_size: int = 1200, max_chunks: int = 16) -> list[str]:
    text = (full_text or '').strip()
    if not text:
        return [title.strip()] if title.strip() else []
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n and len(chunks) < max_chunks:
        end = min(start + chunk_size, n)
        if end < n:
            nl = text.rfind('\n', start + chunk_size // 2, end)
            if nl > start:
                end = nl + 1
        piece = text[start:end].strip()
        if piece:
            prefix = f'{title}\n' if start == 0 and title else ''
            chunks.append(f'{prefix}{piece}')
        start = end
    return chunks


def flush_parquet(rows: list[dict], out_path: Path) -> None:
    if not rows:
        return
    table = pa.Table.from_pydict(
        {
            'source_key': [r['source_key'] for r in rows],
            'external_id': [r['external_id'] for r in rows],
            'chunk_index': pa.array([r['chunk_index'] for r in rows], type=pa.int32()),
            'text': [r['text'] for r in rows],
            'embedding': pa.array([r['embedding'] for r in rows], type=pa.list_(pa.float32(), 1024)),
        }
    )
    pq.write_table(table, out_path, compression='zstd')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--splits', nargs='+', default=['aym_norm', 'aym_bb', 'danistay'])
    parser.add_argument('--limit', type=int, default=0, help='Max documents (0 = all)')
    parser.add_argument('--batch-size', type=int, default=128)
    parser.add_argument('--out-dir', type=Path, default=Path('/workspace/vectors'))
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print(f'Loading {MODEL_NAME} on {device} (fp16={device == "cuda"})...')
    model = SentenceTransformer(
        MODEL_NAME,
        device=device,
        model_kwargs={'torch_dtype': torch.float16} if device == 'cuda' else {},
    )
    model.max_seq_length = 1024

    api = HfApi()
    files = sorted(api.list_repo_files(REPO_ID, repo_type='dataset'))
    parquet_files = [
        f for f in files if f.endswith('.parquet') and any(f.startswith(f'data/{s}/') for s in args.splits)
    ]

    total_docs = 0
    total_chunks = 0
    t0 = time.time()

    for shard_idx, rel_path in enumerate(parquet_files):
        if args.limit and total_docs >= args.limit:
            break
        out_file = args.out_dir / f'emb_{shard_idx:04d}_{Path(rel_path).parent.name}_{Path(rel_path).stem}.parquet'
        if out_file.exists():
            print(f'Skipping existing {out_file.name}')
            continue

        print(f'Downloading {rel_path}...')
        local_path = hf_hub_download(REPO_ID, rel_path, repo_type='dataset')
        pf = pq.ParquetFile(local_path)
        out_rows: list[dict] = []

        for rg_idx in range(pf.num_row_groups):
            if args.limit and total_docs >= args.limit:
                break
            table = pf.read_row_group(
                rg_idx, columns=['source', 'document_id', 'id', 'court', 'esas_no', 'karar_no', 'text']
            )
            texts_to_encode: list[str] = []
            meta_for_chunks: list[tuple[str, str, int, str]] = []

            for row in table.to_pylist():
                if args.limit and total_docs >= args.limit:
                    break
                hf_src = (row.get('source') or '').strip()
                source_key = SOURCE_MAP.get(hf_src)
                ext_id = str(row.get('document_id') or row.get('id') or '').strip()[:120]
                text = (row.get('text') or '').strip()
                if not source_key or not ext_id or not text:
                    continue
                title = build_title(
                    hf_src,
                    (row.get('court') or '').strip(),
                    (row.get('esas_no') or '').strip(),
                    (row.get('karar_no') or '').strip(),
                )
                chunks = chunk_document(title, text)
                for idx, chunk in enumerate(chunks):
                    texts_to_encode.append(chunk)
                    meta_for_chunks.append((source_key, ext_id, idx, chunk))
                total_docs += 1

            if texts_to_encode:
                vecs = model.encode(
                    texts_to_encode,
                    batch_size=args.batch_size,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
                for (source_key, ext_id, idx, chunk), vec in zip(meta_for_chunks, vecs):
                    out_rows.append({
                        'source_key': source_key,
                        'external_id': ext_id,
                        'chunk_index': idx,
                        'text': chunk,
                        'embedding': vec.tolist(),
                    })
                total_chunks += len(texts_to_encode)
                elapsed = max(1.0, time.time() - t0)
                print(f'docs={total_docs} chunks={total_chunks} rate={total_chunks / elapsed:.1f} chunks/s')

        flush_parquet(out_rows, out_file)
        print(f'Saved {out_file.name} ({len(out_rows)} chunks)')

    print(f'Done: {total_docs} docs, {total_chunks} chunks in {time.time() - t0:.1f}s')


if __name__ == '__main__':
    main()
