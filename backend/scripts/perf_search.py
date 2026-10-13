"""Search latency check against a synthetic corpus.

Builds a throwaway `lawintel_perf` database by copying the documents in
the development database many times over (varying dates, chambers, a tail
of random words so no two are identical, and a random unit vector as the
embedding), then times the two search legs and the fused search.

It answers "do the indexes get used and is the order of magnitude right?".
It does not answer "how good are the results" — the texts are duplicates
and the vectors are noise — and it is no substitute for measuring against
the real corpus once the backfill has run.

    python scripts/perf_search.py --copies 300        # build + measure
    python scripts/perf_search.py --measure-only      # reuse the database
    python scripts/perf_search.py --drop              # remove it
"""

import argparse
import math
import os
import random
import statistics
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')

import django  # noqa: E402

django.setup()

import psycopg  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connections  # noqa: E402

PERF_DB = 'lawintel_perf'
WORDS = ('tazminat kira tahliye fesih sözleşme miras nafaka velayet icra itiraz vergi ceza idari işlem '
         'kamulaştırma ecrimisil tapu iptal tescil kıdem ihbar işe iade haksız fiil alacak temyiz istinaf').split()
QUERIES = [
    'kira',                                             # one very common word
    'kira sözleşmesinin feshi ve tahliye',              # several common words
    'kiracı kirayı ödemezse ev sahibi ne yapabilir',    # a natural-language question
    'ecrimisil',                                        # a rarer word
    '"kira bedelinin"',                                 # an exact phrase
]


def _admin_conn():
    db = settings.DATABASES['default']
    return psycopg.connect(host=db['HOST'], port=db['PORT'], user=db['USER'], password=db['PASSWORD'],
                           dbname='postgres', autocommit=True)


def drop():
    with _admin_conn() as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{PERF_DB}" WITH (FORCE)')


def use_perf_database():
    settings.DATABASES['default']['NAME'] = PERF_DB
    connections.close_all()


def _random_unit_vector(rng) -> list[float]:
    v = [rng.gauss(0, 1) for _ in range(384)]
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


def build(copies: int):
    from apps.documents.models import Document

    originals = list(Document.objects.values(
        'title', 'doc_type', 'court_chamber', 'esas_no', 'karar_no', 'norm_type', 'full_text', 'source__key',
    ))
    print(f'{len(originals)} source documents × {copies} copies = {len(originals) * copies:,} rows')

    drop()
    with _admin_conn() as conn:
        conn.execute(f'CREATE DATABASE "{PERF_DB}"')
    use_perf_database()
    call_command('migrate', verbosity=0)

    from apps.jurisdictions.models import Source

    sources = {s.key: s for s in Source.objects.all()}
    rng = random.Random(42)
    started = time.time()
    batch = []
    for copy in range(copies):
        for i, row in enumerate(originals):
            tail = ' '.join(rng.choice(WORDS) for _ in range(40))
            batch.append(Document(
                source=sources[row['source__key']], external_id=f'perf-{copy}-{i}',
                title=row['title'], doc_type=row['doc_type'],
                court_chamber=row['court_chamber'] or f'{rng.randint(1, 23)}. Hukuk Dairesi',
                decision_date=date(2005, 1, 1) + timedelta(days=rng.randint(0, 7800)),
                esas_no=f'{rng.randint(2005, 2026)}/{rng.randint(1, 30000)}',
                karar_no=f'{rng.randint(2005, 2026)}/{rng.randint(1, 30000)}',
                norm_type=row['norm_type'], full_text=f"{row['full_text']}\n{tail}",
                embedding=_random_unit_vector(rng),
            ))
        if len(batch) >= 500:
            _flush(batch)
            batch = []
            print(f'  {(copy + 1) * len(originals):,} rows, {time.time() - started:.0f}s', flush=True)
    _flush(batch)
    with connections['default'].cursor() as c:
        c.execute('ANALYZE documents_document')
    print(f'built in {time.time() - started:.0f}s')


def _flush(batch):
    from apps.documents.models import Document
    from apps.search.text import compute_content_hash, normalize_turkish

    for doc in batch:  # bulk_create skips save(), which is what derives these
        doc.normalized_text = normalize_turkish(f'{doc.title} {doc.full_text}')
        doc.content_hash = compute_content_hash(doc.full_text)
    Document.objects.bulk_create(batch)


def _timed(fn, runs=5):
    samples = []
    result = None
    for _ in range(runs):
        t = time.perf_counter()
        result = fn()
        samples.append((time.perf_counter() - t) * 1000)
    return statistics.median(samples), max(samples), result


def measure():
    use_perf_database()
    from apps.documents.models import Document
    from apps.search import embeddings, retrieval

    total = Document.objects.count()
    with connections['default'].cursor() as c:
        c.execute("SELECT pg_size_pretty(pg_total_relation_size('documents_document'))")
        size = c.fetchone()[0]
    print(f'\n{total:,} documents, table + indexes {size}\n')

    rng = random.Random(7)
    query_vector = _random_unit_vector(rng)
    embeddings.embed_query_within = lambda q, timeout: query_vector   # no model: time the database only
    settings.SEARCH_SEMANTIC_MAX_DISTANCE = 2.0                        # random vectors are all "far"
    settings.LIVE_SEARCH_ENABLED = False

    qs = Document.objects.all()
    decisions = Document.objects.filter(doc_type='decision', decision_date__gte=date(2020, 1, 1))
    print(f'{"query":52} {"lexical":>9} {"semantic":>9} {"fused":>9} {"filtered":>9}   matches')
    for q in QUERIES:
        if q.startswith('"'):
            run = lambda: [p for k, p in retrieval.search_pipeline(qs, q) if k == 'result'][0]  # noqa: E731
            med, worst, result = _timed(run)
            print(f'{q:52} {"":>9} {"":>9} {med:8.0f}ms {"":>9}   {len(result["documents"])} (phrase)')
            continue
        lex, _, (docs, _) = _timed(lambda: retrieval.lexical_search(qs, q))
        sem, _, _ = _timed(lambda: retrieval.semantic_search(qs, q))
        fused, worst, _ = _timed(lambda: retrieval.local_search(qs, q))
        filt, _, _ = _timed(lambda: retrieval.local_search(decisions, q))
        any_term = retrieval.build_text_queries(q)[1]
        matches = qs.filter(search_vector=any_term).count()
        print(f'{q:52} {lex:7.0f}ms {sem:7.0f}ms {fused:7.0f}ms {filt:7.0f}ms   {matches:,}')

    med, _, _ = _timed(lambda: list(decisions.defer(*retrieval.HEAVY_FIELDS).order_by('-decision_date')[:500]))
    print(f'\nbrowse (no query, filtered, newest 500): {med:.0f}ms')
    med, _, _ = _timed(lambda: list(qs.filter(esas_no='2021/7042')[:5]))
    print(f'esas number lookup: {med:.1f}ms')
    med, _, _ = _timed(lambda: sorted(qs.exclude(court_chamber='').order_by().values_list('court_chamber', flat=True).distinct()))
    print(f'chamber list (uncached): {med:.0f}ms')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--copies', type=int, default=300)
    parser.add_argument('--measure-only', action='store_true')
    parser.add_argument('--drop', action='store_true')
    args = parser.parse_args()
    if args.drop:
        drop()
        print('dropped')
    else:
        if not args.measure_only:
            build(args.copies)
        measure()
