# LawIntel Development Plan

**Status:** Active — design phase complete, implementation pending
**Companion:** `docs/semantic_search/approach.md`, `docs/technical.md`, `docs/product.md`

---

## 1. Current State

| Component | Status | Notes |
|-----------|--------|-------|
| PostgreSQL + pgvector | ✅ Running on Contabo VPS (144.91.86.196:5432) | `shm_size=2g`, `shared_buffers=128MB` |
| Documents in DB | ~2.46M | Growing via yargitay import |
| Yargitay import | 🔄 Running in `lawintel-yargitay-import` container | Unlimited (`--limit 0`), all 17 HF shards |
| Documents with embeddings | ~140k (Qwen3-Embedding-0.6B, 1024-d) | From parts 00000–00013 |
| Partial HNSW index | ✅ Built (`documents_document_embedding_hnsw_partial`) | `WHERE embedding IS NOT NULL`, `m=16`, `ef_construction=64` |
| Semantic search model | ✅ Qwen3-Embedding-0.6B | Replaced BAAI/bge-m3; query and document vectors match |
| SEARCH_SEMANTIC_MAX_DISTANCE | ✅ 0.5 | Raised from 0.17 — 0.17 returned zero results |
| SEARCH_QUERY_EMBED_TIMEOUT | ✅ 30s | Raised from 4s — Qwen model load takes ~7s on CPU |
| Embedding query path | ✅ Direct call (no ProcessPool) | Pool hung inside Docker; signal.alarm timeout instead |

**What's missing:** BM25/FTS, chunk-level embeddings, hybrid search, eval harness.

---

## 2. Goal

Production-quality semantic search over ~10M Turkish legal documents (decisions + legislation) that reliably returns relevant results for short natural-language queries like `"hakaret davaları"`.

Current pure-dense search fails on short queries because whole-document embeddings dilute passage-level signal. We need a hybrid approach.

---

## 3. Phased Approach

### Phase A: BM25 / PostgreSQL Full-Text Search (Immediate)

**Goal:** Give short queries a reliable recall path independent of embedding similarity.

**Tasks:**
1. Add `tsvector` column to `documents_document` with Turkish text search config
2. Create GIN index on the tsvector column
3. Build `full_text_search(qs, q)` — Django ORM query using `SearchQuery` + `SearchRank`
4. Fuse FTS results with dense results via Reciprocal Rank Fusion (RRF, k=60)
5. Expose `hybrid_search(qs, q)` in `apps/search/retrieval.py`
6. Add `--search-mode` flag (dense / fts / hybrid) to search views

**Success criteria:** Recall@10 > 0.8 on short legal queries (from `docs/semantic_search/eval_queries.jsonl`)

---

### Phase B: Chunk-Level Dense Vectors

**Goal:** Solve vector dilution — one 1024-d vector per 120k-character document loses passage-level signal.

**Tasks:**
1. Add `DocumentChunk.embedding` VectorField (1024-d, pgvector) — already modeled in `technical.md §4.1`
2. Write chunking script: split `full_text` into overlapping chunks (~512 tokens, 50-token overlap) using Qwen tokenizer
3. Write chunk embedding pipeline: local LM Studio or Cloudflare Workers AI `@cf/qwen/qwen3-embedding-0.6b`
4. Store chunk vectors in `documents_documentchunk.embedding`
5. Build HNSW index on `documents_documentchunk.embedding`
6. Semantic search falls back to document-level embedding when no chunk matches

**Storage note:** At 10M docs × ~20 chunks/doc × 1024-d ≈ 20M vectors. Plan HNSW build strategy accordingly (single-worker, increased shm_size, or offline build).

---

### Phase C: Hybrid Search (BM25 + Dense, RRF Fusion)

**Goal:** Combine exact-term matching (BM25) with semantic similarity (dense) for best recall and precision.

**Tasks:**
1. Run BM25 (FTS) and dense search in parallel
2. Fuse via Reciprocal Rank Fusion: `score = sum(1 / (k + rank))`, k=60
3. Return top-N fused results, deduplicated by content hash
4. Add search mode selection in UI (keyword / semantic / hybrid)
5. Tune `SEARCH_SEMANTIC_MAX_DISTANCE` and fusion weights based on eval results

---

### Phase D: Query Expansion / Rewriting (Optional)

**Goal:** Short queries lack disambiguating context.

**Tasks:**
1. LLM rewrites short query into longer, domain-specific form (add likely TCK article numbers, legal synonyms)
2. Run rewritten query through hybrid pipeline
3. Keep original query as fallback
4. Cache rewritten queries per query hash

---

### Phase E: Two-Stage Retrieve → Re-Rank (Chat/RAG only)

**Goal:** High precision for AI Assistant answers, not every search listing.

**Tasks:**
1. Retrieve 50 candidates via hybrid search
2. Re-rank with cross-encoder or LLM judge over full text
3. Cache re-rank results per query hash
4. Use only in `retrieve_with_progress()` (AI Sohbet grounding), not `DocumentSearchView`

---

## 4. Evaluation Benchmark

See `docs/semantic_search/approach.md §5` for full methodology.

**Eval query set:** `docs/semantic_search/eval_queries.jsonl` (20 curated Turkish legal queries)

**Metrics:** Recall@K, MRR@K, Precision@K, null-rate, LLM-as-judge relevance

**Comparison matrix (target):**

| Approach | Recall@10 | Precision@5 | Latency (p95) | Complexity |
|----------|-----------|-------------|---------------|------------|
| Dense only (current) | TBD | TBD | ~8s cold | Low |
| BM25 / FTS only | TBD | TBD | <100ms | Low |
| Hybrid (RRF) | TBD | TBD | ~1s | Medium |
| Chunk-level dense | TBD | TBD | ~1s | Medium |
| Hybrid + LLM rewrite | TBD | TBD | ~3–5s | High |

**Regression gate:** Any retrieval change must not reduce Recall@10 below baseline, must keep search listing p95 < 2s, and must pass LLM judge at ≥70% relevant@5.

---

## 5. Implementation Order

1. **Stop** yargitay import container when convenient (most yargitay docs already imported)
2. **Build eval harness** (`manage.py eval_search`) against `docs/semantic_search/eval_queries.jsonl`
3. **Phase A:** Enable PostgreSQL FTS (Turkish config) + GIN index + hybrid fusion
4. **Run eval:** Compare dense-only vs. FTS-only vs. hybrid
5. **Phase B:** If numbers justify, implement chunk-level embedding pipeline
6. **Phase C:** Full hybrid BM25 + dense with RRF
7. **Phase D/E:** Query rewriting and re-ranking (chat-only)

---

## 6. Known Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Storage amplification (chunk-level vectors 5–10x) | High at 10M docs | Evaluate storage cost before Phase B; consider single-worker HNSW build |
| Turkish FTS stemming quality | Medium | Test recall on eval queries; supplement with `pg_trgm` trigrams if needed |
| Short query ambiguity | High | Phase D (LLM rewrite) adds legal context |
| HNSW build blocked by Docker shm | Medium | Use single-worker build or increase `shm_size`; or build offline |
| Import process buffering hides progress | Low | Use `python -u` for unbuffered output in detached containers |

---

## 7. Files to Create / Modify

**New files:**
- `docs/semantic_search/approach.md` ✅ created
- `docs/semantic_search/eval_queries.jsonl` ✅ created
- `docs/semantic_search/README.md` ✅ created
- `docs/development_plan.md` ✅ this file
- `backend/management/commands/eval_search.py` — TBD
- `backend/apps/search/full_text.py` — TBD (BM25/FTS implementation)
- `backend/apps/search/chunk_embed.py` — TBD (chunk-level pipeline)

**Modified files:**
- `apps/search/retrieval.py` — add `full_text_search()`, `hybrid_search()`
- `apps/search/embeddings.py` — Qwen3-Embedding-0.6B ✅ done
- `config/settings/base.py` — timeout and threshold ✅ done
- `documents/models.py` — `DocumentChunk.embedding` VectorField (already modeled)

---

## 8. Immediate Next Steps

1. Let yargitay import finish (or stop it — most yargitay docs already imported)
2. Run the monitor to confirm import status
3. Build `manage.py eval_search` and populate `relevant_doc_ids` in `eval_queries.jsonl`
4. Implement Phase A (PostgreSQL FTS + hybrid fusion)
