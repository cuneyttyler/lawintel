# Ontology-Based Search: Development Plan

**Location:** `docs/ontology_search/development_plan.md`
**Status:** Active — design phase complete
**Companion:** `docs/ontology_search/approach.md`, `docs/ontology_search/ontology_schema.md`, `docs/ontology_search/legal_ontologies.md`

---

## 1. Current State

| Component | Status |
|-----------|--------|
| PostgreSQL + pgvector | ✅ Running on Contabo VPS |
| Documents in DB | ~2.67M and growing (yargitay import running) |
| Documents with embeddings | ~140k (Qwen3-Embedding-0.6B, 1024-d) |
| Partial HNSW index | ✅ Built on `embedding IS NOT NULL` |
| Semantic search model | ✅ Qwen3-Embedding-0.6B |
| Ontology infrastructure | ❌ Not started — Neo4j not provisioned |
| Ontology extraction pipeline | ❌ Not started |
| Ontology-based search | ❌ Not started |
| Hybrid fusion (ontology + vector + BM25) | ❌ Not started |

---

## 2. Goal

Production-quality multi-phased legal search combining:

1. **Ontology-based search** (Neo4j graph matching on life ontology)
2. **Vector-based search** (Qwen3-Embedding-0.6B, pgvector HNSW)
3. **BM25-based search** (PostgreSQL FTS)
4. **Fusion** (RRF or learned weighting)

**Fundamental principle:** We are building an **ontology of life**, not a legal ontology. Legal concepts are a thin layer on top of life domains (healthcare, medicine, finance, psychology, science, etc.).

---

## 3. Implementation Phases

### Phase 0: Infrastructure & Foundation (Weeks 1-2)

**Tasks:**
1. Provision Neo4j instance (Docker container on VPS)
2. Import LKIF Core 1.1 + LegalRuleML 1.0 into Neo4j using Neo4j Ontology Graph Specification (Turtle format) — **legal extension layer**, not the base
3. Set up Neo4j connection in Django settings
4. Create Neo4j Docker service in `deploy/docker-compose.yml`
5. Create minimal life ontology schema with core domains (healthcare, finance, private_life, employment, property, commerce, technology, environment, education, government, military)

**Deliverable:** Running Neo4j with life ontology base + legal extensions loaded

---

### Phase 1: Ontology Extraction Pipeline (Weeks 2-4)

**Tasks:**
1. Write `backend/apps/search/ontology_extract.py`:
   - LLM prompt template for extracting ontological representation from document (life-first)
   - Input: document full_text + current ontology schema
   - Output: JSON with life_domain, case_type, actors, institutions, interactions, mental_states
   - Stop point enforcement (max 5 primitives, max N tags per category)
2. Batch process existing documents with embeddings (~140k) to extract ontological data
3. Store extracted ontology data in Neo4j (Document → Domain/CaseType/Actor/Institution/Interaction/MentalState nodes)
4. Store ontology schema as `ontology_schema.json` and `ontology_schema.owl`
5. Implement schema evolution: LLM proposes new life domain concepts; human/AI validation approves

**Deliverable:** ~140k documents with ontological representations in Neo4j

---

### Phase 2: Query Ontology Extraction & Graph Matching (Weeks 4-6)

**Tasks:**
1. Write `backend/apps/search/ontology_query.py`:
   - LLM prompt template for converting user query to ontological representation
   - Input: user query + current ontology schema
   - Output: JSON ontological representation (life_domain, case_type, actors, institutions, interactions, mental_states)
2. Build Neo4j Cypher queries for graph matching:
   - Match on life_domain
   - Match on case_type
   - Partial match on actors/institutions/interactions/mental_states/domains
   - Multi-hop traversal (Actor → Interaction → Actor)
3. Create `ontology_search(qs, q)` function in `apps/search/retrieval.py`
4. Integrate with existing search pipeline (`search_pipeline` in retrieval.py)

**Deliverable:** Ontology-based search returning ranked document lists

---

### Phase 3: PostgreSQL FTS / BM25 (Weeks 6-7)

**Tasks:**
1. Add `tsvector` column to `documents_document` with Turkish config
2. Create GIN index on tsvector
3. Build `full_text_search(qs, q)` function
4. Integrate into search pipeline

**Deliverable:** BM25 search leg working alongside dense and ontology

---

### Phase 4: Hybrid Fusion (Weeks 6-8)

**Tasks:**
1. Implement RRF fusion: `score = sum(1 / (k + rank))`, k=60
2. Implement weighted sum fusion (tunable weights)
3. Create `hybrid_search(qs, q)` in `apps/search/retrieval.py`
4. Add `--search-mode` flag to search views (dense / fts / ontology / hybrid)
5. Wire fusion into `DocumentSearchView` and `DocumentSearchStreamView`

**Deliverable:** Hybrid search endpoint returning fused results

---

### Phase 5: Evaluation & A/B Testing (Weeks 8-10)

**Tasks:**
1. Build `manage.py eval_search` command
2. Populate `docs/ontology_search/eval_queries.jsonl` with `relevant_doc_ids`
3. Run A/B tests across all strategy combinations (A-H from approach.md)
4. Collect metrics: Recall@K, MRR@K, Precision@K, null-rate, latency p95
5. Populate comparison matrix in `docs/semantic_search/approach.md §5.4`

**Deliverable:** Data-backed decision on best retrieval strategy

---

### Phase 6: Production Deployment (Weeks 10-12)

**Tasks:**
1. Deploy Neo4j to production VPS
2. Run ontology extraction on all ~2.6M documents (batch processing)
3. Enable hybrid search behind feature flag
4. Gradually roll out winning strategy based on A/B results
5. Monitor latency, recall, and user feedback

**Deliverable:** Production ontology-enhanced search

---

## 4. Infrastructure Requirements

| Component | Specification | Purpose |
|-----------|---------------|---------|
| Neo4j | Docker container, 4GB+ RAM | Ontology graph storage + Cypher queries |
| Neo4j Vector Index | Native HNSW | Chunk embeddings + graph in one query |
| PostgreSQL FTS | `tsvector` + GIN index | BM25 leg |
| Python | `neo4j` driver, `py2neo` or `neomodel` | Django ↔ Neo4j connection |
| LLM | Qwen3-Embedding-0.6B (local) or Cloudflare API | Ontology extraction + query conversion |

**Estimated storage:**
- Neo4j: ~10-20 GB for 2.6M documents × ~20 nodes/doc
- PostgreSQL FTS index: ~5-10 GB additional

---

## 5. Files to Create

| File | Purpose | Phase |
|------|---------|-------|
| `docs/ontology_search/approach.md` | ✅ Created | — |
| `docs/ontology_search/legal_ontologies.md` | ✅ Created | — |
| `docs/ontology_search/ontology_schema.md` | ✅ Created | — |
| `docs/ontology_search/development_plan.md` | This file | — |
| `docs/ontology_search/eval_queries.jsonl` | Curated query set for A/B testing | Phase 5 |
| `backend/apps/search/ontology_extract.py` | LLM-based document → ontology extraction | Phase 1 |
| `backend/apps/search/ontology_query.py` | Query → ontology + Neo4j matching | Phase 2 |
| `backend/apps/search/ontology_fusion.py` | Fusion of ontology + vector + BM25 | Phase 4 |
| `backend/apps/search/full_text.py` | PostgreSQL FTS implementation | Phase 3 |
| `backend/management/commands/eval_search.py` | Evaluation harness | Phase 5 |
| `deploy/docker-compose.yml` | Add Neo4j service | Phase 0 |

---

## 6. Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Neo4j infrastructure overhead | Medium | Run as separate Docker container; size appropriately |
| Ontology extraction cost (LLM tokens) | High | Batch process; cache extractions; use smaller model for extraction |
| Schema evolution complexity | Medium | Human-in-the-loop for approvals; competency questions for auto-validation |
| Graph query latency | Medium | Limit traversal depth; use Neo4j native indexes |
| Multi-modal fusion tuning | Medium | A/B test different fusion strategies and weights |
| Life domain coverage | High | Start with major domains (healthcare, finance, private_life, etc.); let documents teach the system new concepts |

---

## 7. Immediate Next Steps

1. **Wait for yargitay import to finish** (running in `lawintel-yargitay-import` container)
2. **Provision Neo4j** on the VPS (add to `deploy/docker-compose.yml`)
3. **Import LKIF Core + LegalRuleML** into Neo4j using Neo4j Ontology Graph Specification
4. **Write `ontology_extract.py`** and batch-process existing embedded documents
5. **Build `ontology_query.py`** and integrate with search pipeline
6. **Implement Phase A (FTS)** from `docs/development_plan.md` in parallel
7. **Run A/B tests** once all three legs are operational

---

## 8. References

- LKIF Core 1.1 (Hoekstra et al., 2009) — 158 nodes, 138 relationships
- LegalRuleML 1.0 (OASIS, 2021) — obligations, permissions, prohibitions
- Neo4j Ontology Graph Specification — property graph schema format
- TrustGraph Ontology RAG (2025) — retrieve relevant ontology subset per query
- LRI-Core (Breuker & Winckers, 2003) — roles, occurrences, events
- Legal ontology search methodologies (early 2000s → LLM era, 2024-2026)
