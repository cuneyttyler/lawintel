# Semantic Search for Legal Documents: Problem, Methods, and Approach

**Location:** `docs/semantic_search/approach.md`
**Status:** Design document — intended to guide retrieval architecture before the RAG eval harness is built (see `technical.md §9`).
**Audience:** Backend/search engineers, product, and anyone evaluating retrieval quality for LawIntel.

---

## 1. Problem Statement

Users enter short, natural-language legal queries (e.g. `"hakaret davaları"` — "insult lawsuits") and expect relevant decisions from a corpus where individual documents routinely contain **10s of thousands of tokens** (a Turkish civil/criminal decision can easily be 50k–150k characters including procedural history, reasoning, and disposition).

Semantic search alone on full-document embeddings currently fails this use case for three compounding reasons:

| Issue | What happens |
|-------|--------------|
| **Vector dilution** | A 120k-character document is embedded into a single 1024-d vector. The signal for "insult" is drowned out by procedural boilerplate, party names, and unrelated reasoning paragraphs. |
| **Query brevity** | A 2-token query (`hakaret davaları`) has almost no disambiguating context. The same embedding space region matches thousands of documents; cosine distance alone cannot separate the relevant few. |
| **Distance threshold rigidity** | With `SEARCH_SEMANTIC_MAX_DISTANCE = 0.17`, nothing matches; at `0.5`, everything matches (FETÖ cases scored 0.32–0.35 for an insult query). There is no sweet spot that returns *only* insult lawsuits. |

Observed failure mode (production, 140k embedded docs): querying `"hakaret davaları"` returns Danıştay 5th Chamber FETÖ-membership decisions at distance ~0.32 — topically adjacent (public law, criminal procedure) but substantively unrelated to insult offenses.

---

## 2. Challenges Specific to Legal Retrieval

### 2.1 Length mismatch (short query vs. long document)
Dense embedding models compress an entire document into one fixed-size vector. Legal documents are **heterogeneous**: header metadata, parties, procedural history, factual findings, legal reasoning, and disposition. A single vector cannot preserve "this paragraph about insult elements at paragraph 17" vs. "this paragraph about court fees at paragraph 42."

### 2.2 Vocabulary mismatch (legal Turkish)
Query terms may not appear verbatim in relevant documents:
- `"hakaret"` vs. `"kıskançlık"`, `"onur"`, `"namus"` in the reasoning
- `"dava"` vs. `"davacılık"`, `"dilekçe"`, `"dava açma"`
- Legal synonyms and archaic Ottoman-influenced terminology are common in older decisions.

Dense vectors help here (they capture semantic similarity), but only if the relevant *passage* is represented, not diluted by the whole document.

### 2.3 The "needle in haystack" recall problem
At 2.4M documents, even a perfect embedding model returns hundreds of candidates within any reasonable cosine threshold. Without a second-stage filter, the UI shows the wrong subset and the user concludes search is broken.

### 2.4 Turkish language specifics
- Agglutination: `"davada"`, `"davayı"`, `"davalılar"` share the root `"dava"`.
- Case-insensitivity and diacritics (`ş`, `ğ`, `ı`, `ö`, `ü`, `ç`) matter.
- BM25-style tokenization must handle Turkish correctly or recall collapses.

---

## 3. Existing Methodologies

### 3.1 Sparse retrieval: BM25 / inverted index
**How it works:** Term-frequency × inverse-document-frequency over an inverted index. Exact token matches score highly; rare terms dominate.

| Pros | Cons |
|------|------|
| Excellent for short queries with rare terms (`"hakaret"` is rare enough to be discriminative) | Vocabulary mismatch: synonyms missed entirely |
| Transparent, explainable scores | No semantic understanding |
| Cheap to build and query (PostgreSQL FTS, Elasticsearch, Lucene) | Turkish tokenization must be correct |

**Legal-search status:** This is what incumbents (Lexpera/Kazancı) built their moat on — keyword search over millions of decisions works because lawyers search specific statutes, article numbers, and case types.

### 3.2 Dense retrieval: single-vector embedding (current LawIntel approach)
**How it works:** Encode query and document with a bi-encoder (Qwen3-Embedding-0.6B, 1024-d), rank by cosine distance.

| Pros | Cons |
|------|------|
| Captures synonyms and paraphrase | Whole-document vector dilutes passage-level signal |
| One index, one distance function | Short queries return topically adjacent but wrong results |
| pgvector HNSW index scales to millions | No way to say "this paragraph matched" |

### 3.3 Late interaction: ColBERT / ColPali
**How it works:** Encode query and document into **per-token** vectors; at query time, compute max-similarity between each query token and all document tokens (MaxSim), then sum.

| Pros | Cons |
|------|------|
| Best of both worlds: term-level matching + semantic similarity | Much larger index (per-token vectors) |
| Handles long documents naturally (relevant tokens rise to the top) | Slower query time, more storage |
| Shown effective on long documents (BEIR, LongBench) | Less mature tooling than bi-encoders |

### 3.4 Hybrid search: BM25 + dense vector, fused
**How it works:** Run BM25 and dense search independently, then combine scores via Reciprocal Rank Fusion (RRF) or weighted sum.

| Pros | Cons |
|------|------|
| BM25 catches exact-term matches (statutes, rare keywords) | Two indexes to maintain |
| Dense catches semantic paraphrase | Fusion weighting is tunable and query-dependent |
| Industry standard for production RAG (per legal-AI literature) | More complex pipeline |

### 3.5 Query expansion / rewriting
**How it works:** An LLM rewrites the short query into a longer, more specific one before embedding: `"hakaret davaları"` → `"Turkish Penal Code Article 126 insult offense elements complaint requirements court of cassation precedent"`.

| Pros | Cons |
|------|------|
| Adds disambiguating context | LLM latency and cost |
| Can inject legal domain knowledge (TCK article numbers) | Risk of query drift (rewriting changes intent) |

### 3.6 Two-stage: retrieve → re-rank
**How it works:** Stage 1 retrieves 100–500 candidates cheaply (BM25 or dense). Stage 2 re-ranks with a heavier cross-encoder or LLM judge over full text.

| Pros | Cons |
|------|------|
| Highest accuracy possible | Slowest path; needs caching |
| LLM judge can read full document and decide relevance | Not viable for every user query without strict budgeting |

---

## 4. Our Approach (Suggested, Tiered)

Given LawIntel's constraints (PostgreSQL + pgvector, 2.4M documents, Turkish legal corpus, no dedicated search infra team), we recommend a **phased hybrid** rather than betting on a single technique.

### Phase A: BM25 / PostgreSQL Full-Text Search (immediate, low effort)
- Enable PostgreSQL FTS (`tsvector` + `ts_rank_cd`) over `full_text` with Turkish configuration (`turkish` text search config).
- Query path: exact-term and phrase search over the index.
- Role: the **primary recall engine** for short queries like `"hakaret davaları"`.
- Fallback: if FTS returns zero, degrade gracefully to dense semantic search.

**Why first:** It directly solves the short-query problem. `"hakaret"` as a rare term will surface insult decisions regardless of document length.

### Phase B: Chunk-level dense vectors + document-level fallback
Instead of one vector per 120k-character document:
- Split documents into overlapping chunks (e.g. 512 tokens, 50-token overlap) at ingestion.
- Embed each chunk separately with Qwen3-Embedding-0.6B.
- Store chunk vectors in `documents_documentchunk.embedding` (already modeled in `technical.md §4.1`).
- At query time: search chunks, return parent documents deduplicated by content hash.
- Fall back to document-level embedding only when no chunk matches.

**Why:** Solves the length-mismatch problem. The relevant paragraph about insult elements gets its own vector and can score highly without being diluted by unrelated reasoning.

### Phase C: Hybrid BM25 + dense, fused with RRF
- Run BM25 (FTS) and dense (chunk or document) in parallel.
- Fuse via Reciprocal Rank Fusion: `score = sum(1 / (k + rank))` over both lists, `k = 60`.
- Return top-N fused results.

**Why:** BM25 handles exact legal terminology; dense handles paraphrase. This is the production-standard pattern for legal RAG (see §5 references).

### Phase D: LLM-assisted query rewriting (optional, higher cost)
- Before retrieval, ask a small/fast LLM to rewrite the query: expand synonyms, add likely TCK article numbers, clarify intent.
- Run the rewritten query through the hybrid pipeline.
- Keep the original query as a fallback.

**Why:** Short queries are inherently ambiguous. An LLM can inject legal context that a 2-token query lacks.

### Phase E: Two-stage retrieve → re-rank (for chat/RAG, not every search)
- For AI Assistant answers (not the search listing), retrieve 50 candidates, then re-rank with a cross-encoder or LLM judge over full text.
- Cache re-rank results per query hash.

**Why:** Chat answers need higher precision than search listings; the latency budget is higher because the user is waiting for an answer, not a result list.

---

## 5. Evaluation Benchmark

Before shipping any change to retrieval, we need a measurable baseline and a way to compare approaches. The document at `technical.md §9` notes this eval harness is not yet built — this section defines it.

### 5.1 Curated Turkish legal Q&A set
Create a small, human-annotated dataset: `docs/semantic_search/eval_queries.jsonl`

Format per line:
```json
{
  "query": "hakaret davalarında tenbih şartı",
  "expected_doc_ids": ["uuid-1", "uuid-2"],
  "relevant_doc_ids": ["uuid-1", "uuid-2", "uuid-5"],
  "notes": "TCK md. 126'den tenbih hakkında"
}
```

Target: 50–100 queries covering:
- Short queries (1–3 tokens): `"hakaret davaları"`, `"tenbih şartı"`
- Medium queries (5–10 tokens): `"işten çıkarma davasında yeniden işe geçme şartları"`
- Long natural-language queries: `"kiracı kirayı ödemediği için boşaltma davası açabilir miyim"`
- Statute-specific: `"TCK 126/1 göre hakaret cezası"`

### 5.2 Metrics
| Metric | Definition |
|--------|------------|
| **Recall@K** | % of queries where at least one expected doc appears in top-K |
| **MRR@K** | Mean Reciprocal Rank of the first relevant doc |
| **Precision@K** | % of top-K results judged relevant by LLM evaluator |
| **Null-rate** | % of queries returning zero results |

### 5.3 LLM-as-judge evaluation
For each query and approach, present the top-5 results (title + full text excerpt) to an LLM judge with the prompt:

> QUERY: "{query}"
> DOCUMENT N: [title + full text]
> Judge: RELEVANT / PARTIAL / NOT_RELEVANT — one sentence reason.

Aggregate per approach: % relevant@5, mean distance, latency.

### 5.4 Comparison matrix (target)

| Approach | Recall@10 | Precision@5 | Latency (p95) | Index size | Complexity |
|----------|-----------|-------------|---------------|------------|------------|
| Dense only (current) | ? | ? | ~8s cold | 1 × doc | Low |
| BM25 / FTS only | ? | ? | <100ms | 1 × doc | Low |
| Hybrid (RRF) | ? | ? | ~1s | 2 × doc | Medium |
| Chunk-level dense | ? | ? | ~1s | ~5–10 × doc | Medium |
| Hybrid + LLM rewrite | ? | ? | ~3–5s | 2 × doc | High |

Populate this table after running the eval harness against the curated set.

### 5.5 Regression gate
Any change to retrieval must:
- Not reduce Recall@10 below the current baseline on the curated set.
- Not increase p95 latency beyond 2s for search listings (chat may exceed).
- Pass the LLM judge at ≥70% relevant@5 on the curated insult/FETÖ-style queries.

---

## 6. Immediate Next Steps

1. **Build the eval harness** (`docs/semantic_search/eval_queries.jsonl` + a management command `manage.py eval_search`).
2. **Enable PostgreSQL FTS** (`tsvector` Turkish config) over `documents_document.full_text` — this is the fastest win for short queries.
3. **Run the comparison matrix** above with dense-only vs. FTS-only vs. hybrid on the curated set.
4. **Decide** based on numbers, not vibes: if FTS alone gives Recall@10 > 0.8 on short legal queries, ship it as the primary recall path and keep dense as semantic fallback.
5. **Only then** invest in chunk-level embeddings or ColBERT if the numbers justify the storage/complexity cost.

---

## 7. References (to verify)

- Robertson & Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond" (Foundations and Trends in IR, 2009) — BM25 foundations.
- Khattab & Zaharia, "ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction over BERT" (SIGIR 2020) — late interaction for long documents.
- LLM-as-judge: Chiang et al., "Vicuna" / Zheng et al., "Judging LLM-as-a-judge" — methodology for LLM-based relevance evaluation.
- Legal RAG: "Can Large Language Models Empower Legal Text Retrieval?" and related legal-AI benchmarks (CaseHOLD, LEDGAR, EUR-Lex) — for domain-specific recall patterns.

**Note:** Replace placeholder `?` values in §5.4 with actual measurements once the eval harness runs. Do not ship retrieval changes based on the current anecdotal FETÖ-vs-insult failure alone.