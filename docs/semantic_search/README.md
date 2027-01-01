# Semantic Search Research & Design

This folder documents the retrieval strategy for LawIntel's legal document search — specifically the problem of matching **short natural-language queries** against **long legal documents** (10s of thousands of tokens).

## Contents

| File | Purpose |
|------|---------|
| `approach.md` | Full design document: problem, challenges, existing methodologies, our phased approach, and evaluation benchmark. |
| `eval_queries.jsonl` | Curated Turkish legal query set for benchmarking retrieval approaches (query, expected/relevant doc IDs, domain, notes). |

## Status

This is a **design document**, not implementation. The eval harness referenced here (`manage.py eval_search`) is not yet built — see `technical.md §9`.

## How to use

1. Read `approach.md` for the problem analysis and recommended phased approach (BM25/FTS → chunk-level dense → hybrid RRF → LLM rewrite → re-rank).
2. Populate `eval_queries.jsonl` with `relevant_doc_ids` once human annotators label known-good results.
3. Build `manage.py eval_search` to run Recall@K / MRR@K / LLM-judge comparison across approaches.
4. Populate the comparison matrix in `approach.md §5.4` with real numbers before shipping any retrieval change.

## Related

- `docs/technical.md` — overall architecture, §7 (full-text search), §9 (observability & RAG eval), §13 (open technical decisions).
- `docs/product.md` — product requirements, §5 (AI Assistant design principles), §6 (unified search).
- `backend/apps/search/retrieval.py` — current search pipeline (`semantic_search`, `local_search`, `search_pipeline`).
- `backend/apps/search/embeddings.py` — current embedding implementation (Qwen3-Embedding-0.6B).
