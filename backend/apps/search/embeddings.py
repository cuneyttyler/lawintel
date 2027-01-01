"""Self-hosted multilingual embeddings for semantic search using Qwen3-Embedding-0.6B.

Model: Qwen/Qwen3-Embedding-0.6B (~0.6B params) — 1024-dimensional outputs,
32K context window. This matches the model used to generate the document
embedding files imported from the embeddings directory, so query and document
vectors live in the same space.

The model and its weights are loaded lazily (first call, not import time) so
importing this module doesn't pay the load cost for code paths that never
call it, and so a missing/not-yet-downloaded model doesn't break the whole
app — only whatever search actually requested it.

Qwen3-Embedding uses last-token pooling over the attention mask (not mean
pooling) and left padding; both are handled below.
"""

import concurrent.futures
import functools
import threading

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

_MODEL_NAME = 'Qwen/Qwen3-Embedding-0.6B'
_MAX_LENGTH = 32768
_DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
_DTYPE = torch.float16 if _DEVICE == 'cuda' else torch.float32


def _last_token_pool(last_hidden_states, attention_mask):
    """Return the embedding of the last non-padded token for each sequence."""
    sequence_lengths = attention_mask.sum(dim=1) - 1
    batch_size = last_hidden_states.shape[0]
    return last_hidden_states[
        torch.arange(batch_size, device=last_hidden_states.device), sequence_lengths
    ]


def _embed_texts(texts, model, tokenizer, device, max_length=_MAX_LENGTH):
    inputs = tokenizer(
        texts,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors='pt',
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.inference_mode():
        outputs = model(**inputs, use_cache=False)
        pooled = _last_token_pool(outputs.last_hidden_state, inputs['attention_mask'])
        pooled = torch.nn.functional.normalize(pooled, p=2, dim=1)
    return pooled.cpu().numpy().astype(np.float32)


@functools.lru_cache(maxsize=1)
def _get_model():
    tokenizer = AutoTokenizer.from_pretrained(
        _MODEL_NAME, trust_remote_code=True, padding_side='left'
    )
    model = AutoModel.from_pretrained(
        _MODEL_NAME, trust_remote_code=True, dtype=_DTYPE
    )
    model.to(_DEVICE)
    model.eval()
    return model, tokenizer


def embed_passage(text: str) -> list[float]:
    model, tokenizer = _get_model()
    vecs = _embed_texts([text], model, tokenizer, _DEVICE)
    return vecs[0].tolist()


def embed_query(text: str) -> list[float]:
    model, tokenizer = _get_model()
    vecs = _embed_texts([text], model, tokenizer, _DEVICE)
    return vecs[0].tolist()


def embed_passages(texts: list[str]) -> list[list[float]]:
    """Batch form of embed_passage. For Celery workers only."""
    model, tokenizer = _get_model()
    vecs = _embed_texts(texts, model, tokenizer, _DEVICE)
    return [vector.tolist() for vector in vecs]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    # Both vectors are already L2-normalized, so a plain dot product IS
    # cosine similarity here.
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
    `timeout` seconds. The model is loaded lazily on first call (~4-8s on CPU),
    so the first search pays that cost; subsequent calls are fast.

    Runs embed_query directly (no subprocess pool) to avoid multiprocessing
    hangs inside Docker containers. A cold start may take longer than `timeout`
    on the very first call, but afterwards responses are sub-second."""
    from django.conf import settings

    if not settings.EMBEDDINGS_ENABLED:
        return None

    try:
        import signal

        def _handler(signum, frame):
            raise TimeoutError()

        old_handler = signal.signal(signal.SIGALRM, _handler)
        signal.setitimer(signal.ITIMER_REAL, timeout)
        try:
            return embed_query(text)
        except TimeoutError:
            return None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
    except (ImportError, AttributeError):
        # Non-Unix platform: call directly without alarm-based timeout
        return embed_query(text)


def embed_batch_isolated(items: list[tuple[str, str]], *, timeout: float = 120.0) -> list[list[float]] | None:
    """Same as calling embed_query/embed_passage per item, but run in an
    isolated worker process instead of in-process. This exists because of
    an observed real failure: loading the tokenizer inside the actual
    long-running Django dev server process hit a fatal Rust-level allocation
    failure — not a catchable Python exception, a hard process abort — which
    took the entire server down for every user, not just the one request.

    The worker is a single persistent process reused across calls — only the
    first call anywhere pays the model-load cost; every call after is fast.
    If the worker crashes, `_pool` is reset to None so the next call rebuilds
    it fresh rather than staying permanently broken.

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
