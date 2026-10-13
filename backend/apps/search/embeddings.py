"""Self-hosted multilingual embeddings for semantic search (product.md
§14.2 — the "self-hosted model" path chosen over a paid embeddings API,
since Anthropic doesn't serve one). Model: intfloat/multilingual-e5-small
(~118M params, ~470MB) — chosen over the larger e5-base (~278M params) after
a live crash: loading e5-base inside the actual runserver process hit a
fatal Rust-level allocation failure in the tokenizer, traced to this dev
machine's WSL2 VM alone holding ~9GB of 24GB total system RAM, leaving very
little real headroom regardless of what "free" reports. e5-small trades some
retrieval quality for a meaningfully smaller footprint, which matters more
than quality on a machine this memory-constrained — same reasoning as
picking the smaller model up front would have been, just confirmed by an
actual failure instead of guessed at.

e5 models expect a "query: " / "passage: " prefix on their inputs — this is
how the model was trained, not optional decoration; dropping it measurably
hurts retrieval quality for this model family specifically.

The model and its weights are loaded lazily (first call, not import time) so
importing this module doesn't pay the load cost for code paths that never
call it, and so a missing/not-yet-downloaded model doesn't break the whole
app — only whatever search actually requested it.
"""

import concurrent.futures
import functools
import threading

_MODEL_NAME = 'intfloat/multilingual-e5-small'


@functools.lru_cache(maxsize=1)
def _get_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(_MODEL_NAME)


def embed_passage(text: str) -> list[float]:
    model = _get_model()
    return model.encode(f'passage: {text}', normalize_embeddings=True).tolist()


def embed_query(text: str) -> list[float]:
    model = _get_model()
    return model.encode(f'query: {text}', normalize_embeddings=True).tolist()


def embed_passages(texts: list[str]) -> list[list[float]]:
    """Batch form of embed_passage, run in the calling process. For Celery
    workers only (apps.search.tasks): a worker is already a separate
    process from the web server, so the isolation embed_batch_isolated
    exists to provide comes for free, and one batched encode is far faster
    than one call per document."""
    model = _get_model()
    vectors = model.encode([f'passage: {text}' for text in texts], normalize_embeddings=True, batch_size=16)
    return [vector.tolist() for vector in vectors]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    # Both vectors are already L2-normalized (normalize_embeddings=True
    # above), so a plain dot product IS cosine similarity here.
    return sum(x * y for x, y in zip(a, b))


def _embed_worker(items: list[tuple[str, str]]) -> list[list[float]]:
    """Runs inside the persistent isolated worker — see embed_batch_isolated
    below for why. Must stay a plain module-level function (not a closure)
    so Windows' spawn-based multiprocessing can pickle and re-import it."""
    return [embed_query(text) if kind == 'query' else embed_passage(text) for text, kind in items]


_pool: concurrent.futures.ProcessPoolExecutor | None = None
_pool_lock = threading.Lock()


def _get_pool() -> concurrent.futures.ProcessPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = concurrent.futures.ProcessPoolExecutor(max_workers=1)
        return _pool


def embed_query_within(text: str, timeout: float) -> list[float] | None:
    """The query's embedding, or None if it is not available within
    `timeout` seconds. Unlike embed_batch_isolated, running out of time does
    not discard the worker: on a cold start the model is still loading, and
    throwing the worker away would restart that load on every search. The
    search that timed out runs without its semantic leg; a later one finds
    the worker warm."""
    from django.conf import settings

    if not settings.EMBEDDINGS_ENABLED:
        return None

    global _pool
    pool = _get_pool()
    try:
        future = pool.submit(_embed_worker, [(text, 'query')])
        return future.result(timeout=timeout)[0]
    except concurrent.futures.TimeoutError:
        return None
    except Exception:
        with _pool_lock:
            if pool is _pool:
                _pool = None
        return None


def embed_batch_isolated(items: list[tuple[str, str]], *, timeout: float = 120.0) -> list[list[float]] | None:
    """Same as calling embed_query/embed_passage per item, but run in an
    isolated worker process instead of in-process. This exists because of
    an observed real failure: on this dev machine (WSL2's VM alone holding
    ~9GB of 24GB total system RAM), loading the tokenizer inside the actual
    long-running Django dev server process hit a fatal Rust-level
    allocation failure — not a catchable Python exception, a hard process
    abort — which took the entire server down for every user, not just the
    one request. A ProcessPoolExecutor worker crashing the same way only
    kills that worker; the parent raises a catchable BrokenProcessPool
    instead of dying itself.

    The worker is a **single persistent process reused across calls**, not
    spawned fresh each time — that was a second real bug: a fresh
    subprocess pays the full torch/sentence_transformers import + model
    load cost on every single search or chat request, and under concurrent
    requests on this same memory-constrained machine, multiple subprocesses
    trying to load the model simultaneously piled up and hung the entire
    server (observed directly: three orphaned worker processes stacked
    under one runserver, search and chat both stuck indefinitely at the
    rerank stage). Reusing one warm worker means only the *first* call
    anywhere pays that cost; every call after is fast. If the worker
    crashes, `_pool` is reset to None so the next call rebuilds it fresh
    rather than staying permanently broken.

    Returns None on any failure (crash, timeout) so callers can degrade
    gracefully — the rerank step is a nice-to-have, not something failing
    should be fatal to."""
    from django.conf import settings

    if not settings.EMBEDDINGS_ENABLED:
        return None

    global _pool
    pool = _get_pool()
    try:
        return pool.submit(_embed_worker, items).result(timeout=timeout)
    except Exception:
        with _pool_lock:
            if pool is _pool:  # don't clobber a pool a concurrent call already rebuilt
                _pool = None
        return None
