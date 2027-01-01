# Ontology-Based Legal Search: Problem, Methods, and Approach

**Location:** `docs/ontology_search/approach.md`
**Status:** Design document
**Companion:** `docs/ontology_search/development_plan.md`, `docs/ontology_search/ontology_schema.md`, `docs/ontology_search/legal_ontologies.md`, `docs/semantic_search/approach.md`

---

## 1. Problem Statement

Users enter short, natural-language legal queries (e.g. `"hakaret davaları"` — "insult lawsuits") and expect relevant decisions from a corpus where individual documents routinely contain **10s of thousands of tokens**. A legal case is not just a bag of words — it is a structured narrative involving **actors** (who), **institutions** (where/by whom), **interactions** (what happened), and **types** (what kind of case).

Semantic search alone on whole-document embeddings fails because:

| Issue | What happens |
|-------|--------------|
| **Vector dilution** | A 120k-character document compressed into one 1024-d vector loses passage-level signal |
| **Query brevity** | A 2-token query has no disambiguating context; cosine distance cannot separate relevant from topically-adjacent |
| **Vocabulary mismatch** | Query term `"hakaret"` may not appear verbatim; relevant documents use synonyms or related legal concepts |
| **No structural reasoning** | Vector similarity cannot answer "cases where a bank sued a debtor for non-payment" — it only matches similar text |

Observed failure mode: querying `"hakaret davaları"` returns Danıştay FETÖ cases at distance ~0.32 — topically adjacent (public law, criminal procedure) but substantively unrelated to insult offenses.

---

## 2. Challenges Specific to Legal Ontology Search

### 2.1 The "stop point" problem
A legal case can be detailed indefinitely: actors → sub-actors → roles → capacities → institutions → sub-institutions → interactions → sub-interactions → conditions → exceptions → remedies → appeals → enforcement. **There must be a defined stop point** for how deeply a case representation is detailed, or ontology construction never terminates.

### 2.2 Schema evolution
The legal domain is vast. New case types emerge that don't fit the current schema. The ontology must be **evolvable**: an LLM processing documents should be able to propose schema/vocabulary adjustments that are reviewed and incorporated.

### 2.3 Turkish legal specifics
Agglutination (`davada`, `davayı`, `davalılar`), diacritics (`ş`, `ğ`, `ı`, `ö`, `ü`, `ç`), and legal synonyms (`hakaret` vs. `onur`, `namus`, `kıskançlık`) all complicate both ontology extraction and query matching.

### 2.4 Storage and query complexity
Ontology data stored in a graph database (Neo4j) adds infrastructure complexity. Multi-hop graph queries are powerful but slower than single-vector lookups. The system must balance graph traversal depth with query latency.

### 2.5 Evaluation complexity
Ontology-based search requires a different evaluation framework than pure vector search. We need **A/B testing** comparing:
- Dense vector search only
- BM25 only
- Ontology-based search only
- Combinations (dense + BM25, dense + ontology, all three)

---

## 3. Existing Methodologies

### 3.1 Early 2000s: Ontology-Based Legal IR

| Approach | Key idea | Limitations |
|----------|----------|-------------|
| **LRI-Core** (Breuker & Winckers, 2003) | Core legal ontology covering physical, mental, abstract concepts; roles; occurrences (events/situations) | Manual construction, not scalable to large corpora |
| **LKIF-Core** (Hoekstra et al., 2009) | 15-module OWL ontology: norms, acts, roles, rights, powers, deontic qualifications | Heavy formalism; hard to extend for new domains |
| **FOLaw** (Valente, 1995) | Functional ontology of law as control system of social behavior | Epistemological framework, not operational ontology |
| **OntoLaw** (CEAI, 2008) | Ontology-based legal management and retrieval | Domain-specific; limited to criminal law hearing documents |
| **Lame (2001, 2004)** | IR-oriented legal ontology construction using NLP techniques | Manual NLP pipeline; limited automation |

**Key finding (Springer, 2009):** "Empirical results demonstrate that ontology-based searches generate significantly better results than traditional search methods."

### 3.2 LLM-Era: Ontology + RAG

| Approach | Key idea | Advantages |
|----------|----------|------------|
| **TrustGraph Ontology RAG** (2025+) | Retrieval on ontology itself to select relevant subset per chunk | Consistent extraction; schema-guided precision |
| **TrustGraph / Neo4j Graph RAG** (2025+) | Entity-relationship extraction via LLM → Neo4j property graph + vector index | Multi-hop reasoning; explainable relationships |
| **Frontiers (2026)** | Validation-based LLM pipeline: SPARQL competency questions validate ontology | Semi-autonomous translation of legal norms to ontological models |
| **INFORMATICA (2025)** | Ontology-based knowledge graph for legal queries | Outperforms state-of-the-art NLP and LLMs without domain knowledge |
| **SKYPER (2024)** | Event-aware knowledge hypergraph in hyperbolic space | Captures event hierarchy; avoids vocabulary mismatch |

### 3.3 Technical Standards

| Standard | Purpose | Nodes | Relationships |
|----------|---------|-------|---------------|
| **LKIF Core 1.1** | Core legal ontology: norms, legal sources, rights, powers, persons, roles, acts | 158 | 138 |
| **LegalRuleML 1.0** | Legal rules: obligations, permissions, prohibitions, defeasible strengths | 84 | 64 |
| **Akoma Ntoso** | XML standard for legislation, judgments, legal documents | Document structure | Citations, references |
| **ELI** | European Legislation Identifier — stable identifiers for legislation | Legislation versions | Metadata |
| **CEN MetaLex** | Open XML interchange format for legal resources | Legal sources | Citations |

### 3.4 Graph-RAG Integration

Graph-RAG (Graph-Augmented Retrieval-Augmented Generation) is not a separate retrieval path — it is the **execution engine** that makes ontology-based search practical at scale. In LawIntel's architecture, Graph-RAG sits between the ontology data layer and the fusion layer:

| Graph-RAG Component | Role in LawIntel |
|---------------------|------------------|
| **Neo4j property graph** | Stores document-ontology relationships (Document→CaseType, Document→Actor, Document→Interaction, etc.) as a queryable graph |
| **Native vector index** | Neo4j's built-in HNSW vector index stores Qwen3 chunk embeddings alongside graph nodes, enabling hybrid graph+vector queries in a single Cypher call |
| **Graph traversal** | Multi-hop queries find documents related through shared actors, institutions, or interactions — relationships that vector search cannot infer |
| **LLM-augmented extraction** | LLM extracts ontological entities from documents at ingest time; LLM converts user queries to ontological representations at query time |
| **TrustGraph pattern** | Rather than flooding the LLM context with the full ontology, retrieve only the relevant ontology subset per query, then use it to constrain extraction |

**Why Graph-RAG is essential for this approach:**

1. **Pure vector search cannot do multi-hop reasoning.** Cosine similarity finds similar text, not "cases where Actor A interacted with Actor B through Institution C." Graph traversal answers structural questions directly.

2. **Pure keyword search cannot do semantic expansion.** BM25 finds exact term matches but misses synonyms and paraphrases. Graph-RAG adds the LLM's semantic understanding at both ingest and query time.

3. **The fusion layer needs structured intermediate results.** Each of the three retrieval legs (ontology, vector, BM25) returns a ranked list. Graph-RAG's ontology leg returns graph-traversed results with relationship context, making fusion more meaningful than raw score combination.

4. **Explainability.** A Graph-RAG result can show *why* a document matched: "matched because both cases involve a plaintiff suing a defendant for insult in a criminal court" — not just "cosine distance 0.32."

**Graph-RAG data flow:**

```
Ingest:
Document → LLM extracts entities → Neo4j nodes + relationships
           └─→ Qwen3 embeddings → Neo4j vector index

Query:
User query → LLM converts to ontological representation
           → Neo4j graph traversal (actors, institutions, interactions)
           → Neo4j vector search (chunk embeddings)
           → PostgreSQL BM25 (full-text)
           → RRF fusion → Results
```

**Graph-RAG vs. pure ontology search:**

| Aspect | Pure Ontology Search | Graph-RAG (LawIntel) |
|--------|---------------------|---------------------|
| Schema | Rigid, hand-built | LLM-extracted, evolvable |
| Scale | Small, curated corpora | Millions of documents |
| Vector search | Not integrated | Native Neo4j HNSW index |
| BM25 | Not integrated | PostgreSQL FTS + RRF fusion |
| Explainability | Schema-based reasoning | Graph paths + vector + keyword |

---

## 4. Our Approach: Multi-Phased Ontology-Based Search

LawIntel's search will be **multi-phased**, combining four retrieval legs:

```
Query → Ontological Representation → [Phase 1: Ontology Match]
                                      ↓
                              [Phase 2: Vector Search]
                                      ↓
                              [Phase 3: BM25 Search]
                                      ↓
                              [Phase 4: Fusion → Results]
```

### Phase 1: Query Ontological Representation

The user's query is converted to an ontological representation by an LLM, given the current ontology schema as context.

**Input:** `"hakaret davaları"` (insult lawsuits)
**LLM output (ontological representation):**
```json
{
  "case_type": "criminal_insult",
  "actors": ["plaintiff", "defendant"],
  "institutions": ["court", "prosecutor"],
  "interactions": ["insult", "file_lawsuit"],
  "legal_basis": "TCK Article 126",
  "outcome": "acquittal_or_conviction"
}
```

The LLM is given:
- The current ontology schema (types, institutions, actors, interactions, relationships)
- Competency questions (what the ontology should be able to answer)
- Instructions to propose schema extensions if the query doesn't fit

### Phase 2: Ontology-Based Semantic Search

The query's ontological representation is matched against previously processed documents' ontological data stored in Neo4j.

**Matching strategy:**
- Exact match on `case_type`
- Partial match on `actors` (overlap of actor types)
- Partial match on `institutions` (overlap of institution types)
- Partial match on `interactions` (overlap of interaction types)
- Graph traversal: find documents where actors interact in similar ways

**Example Cypher query:**
```cypher
MATCH (d:Document)-[:HAS_CASE_TYPE]->(ct:CaseType {name: 'criminal_insult'})
MATCH (d)-[:HAS_ACTOR]->(a:Actor)
MATCH (d)-[:HAS_INTERACTION]->(i:Interaction)
WHERE a.type IN ['plaintiff', 'defendant']
  AND i.type IN ['insult', 'file_lawsuit']
RETURN d, count(*) as relevance_score
ORDER BY relevance_score DESC
LIMIT 20
```

**Stop point:** The ontology representation stops at a predefined depth — type, institutions, actors, interactions. No deeper nesting into sub-roles, sub-capacities, etc., unless the LLM proposes and the schema evolves to include them.

### Phase 3: Regular Vector-Based Search

Standard Qwen3-Embedding-0.6B cosine similarity search on document chunks or whole documents, as implemented in `docs/semantic_search/approach.md`.

### Phase 4: BM25-Based Search

PostgreSQL FTS with Turkish `tsvector` + GIN index, as planned in `docs/development_plan.md Phase A`.

### Phase 5: Result Fusion

Three result lists are combined using multiple strategies:

| Strategy | Formula | Best for |
|----------|---------|----------|
| **Reciprocal Rank Fusion (RRF)** | `score = sum(1 / (k + rank))`, k=60 | General purpose; no score calibration needed |
| **Weighted sum** | `score = w1*ontology + w2*vector + w3*bm25` | When one signal is known to be more reliable |
| **Condorcet / Borda count** | Rank-based voting across all three | Robust to outliers |
| **Learned fusion** | ML model trained on A/B test feedback | Production; requires labeled data |

**Default:** RRF with equal weights, tunable via A/B testing.

---

## 5. Ontology Schema: Top-Down Construction

### 5.1 Core Primitives

The ontology is built around four top-level concepts:

```
┌─────────────────────────────────────────────────────────┐
│                    LEGAL CASE                           │
├─────────────┬─────────────┬─────────────┬─────────────┤
│   TYPE      │ INSTITUTIONS│   ACTORS    │ INTERACTIONS│
│ (case kind) │ (courts,    │ (who is     │ (what       │
│             │  agencies)  │  involved)  │  happened)  │
└─────────────┴─────────────┴─────────────┴─────────────┘
         │              │              │              │
         ▼              ▼              ▼              ▼
    criminal_insult  court          plaintiff     insult
    contract_dispute prosecutor      defendant     file_lawsuit
    ...              ...            ...           ...
```

### 5.2 Type Hierarchy (Top-Down)

```
legal_case
├── criminal_case
│   ├── insult_case (TCK 126)
│   ├── theft_case
│   ├── assault_case
│   └── ...
├── civil_case
│   ├── contract_dispute
│   ├── property_dispute
│   ├── family_case
│   │   ├── divorce
│   │   ├── custody
│   │   └── ...
│   └── ...
├── administrative_case
│   ├── annulment_lawsuit
│   ├── full_remedy_case
│   └── ...
├── labor_case
│   ├── dismissal_case
│   ├── reinstatement_case
│   └── ...
├── commercial_case
│   ├── non_compete_case
│   └── ...
└── ...
```

### 5.3 Actor Types

```
actor
├── natural_person
│   ├── plaintiff
│   ├── defendant
│   ├── witness
│   └── victim
├── legal_person
│   ├── company
│   ├── bank
│   ├── government_agency
│   └── municipality
├── legal_professional
│   ├── lawyer
│   ├── prosecutor
│   ├── judge
│   └── notary
└── ...
```

### 5.4 Institution Types

```
institution
├── court
│   ├── criminal_court
│   ├── civil_court
│   ├── administrative_court
│   ├── constitutional_court
│   └── court_of_cassation (yargitay)
├── prosecutor_office
├── police
├── prison
└── ...
```

### 5.5 Interaction Types

```
interaction
├── legal_action
│   ├── file_lawsuit
│   ├── appeal
│   ├── counter_claim
│   └── ...
├── substantive_act
│   ├── insult
│   ├── breach_of_contract
│   ├── non_payment
│   ├── assault
│   └── ...
├── procedural_act
│   ├── hearing
│   ├── evidence_submission
│   ├── judgment
│   └── ...
└── ...
```

### 5.6 Relationships

```
Document -[:HAS_CASE_TYPE]-> CaseType
Document -[:HAS_ACTOR]-> Actor
Document -[:HAS_INSTITUTION]-> Institution
Document -[:HAS_INTERACTION]-> Interaction
Actor -[:IN_INTERACTION_WITH]-> Actor
Actor -[:IN_INTERACTION]-> Interaction
Interaction -[:INVOLVES_INSTITUTION]-> Institution
CaseType -[:GOVERNED_BY]-> LegalStatute
```

### 5.7 Stop Point

The ontology representation stops at:
1. **Case type** (criminal_insult, contract_dispute, ...)
2. **Institutions** (court, prosecutor, ...)
3. **Actors** (plaintiff, defendant, lawyer, ...)
4. **Interactions** (insult, file_lawsuit, judgment, ...)

No deeper nesting into sub-roles, sub-capacities, or sub-conditions unless:
- The LLM processing documents identifies a recurring pattern
- The schema evolution process approves the addition
- The pattern appears in >N documents

---

## 6. Ontology Data Construction Pipeline

```
Document (full_text)
     │
     ▼
LLM extracts ontological representation
     │
     ├── case_type → CaseType node
     ├── actors → Actor nodes
     ├── institutions → Institution nodes
     ├── interactions → Interaction nodes
     │
     ▼
Neo4j graph: Document connected to all extracted nodes
     │
     ▼
OWL/JSON schema file (versioned)
     │
     ▼
Query time: LLM converts query to same representation
     │
     ▼
Graph matching: find documents with overlapping ontology
```

### 6.1 Schema Evolution

When an LLM processing a document encounters a pattern not in the schema:
1. LLM proposes new type/actor/institution/interaction
2. Proposal is stored in `ontology_proposals` table
3. Human reviewer or automated validation (competency questions) approves/rejects
4. Approved additions are incorporated into `ontology_schema.json` / `ontology_schema.owl`
5. Existing documents are re-processed if the new schema applies

---

## 7. Evaluation Framework: A/B Testing

### 7.1 A/B Test Design

| Test Group | Retrieval Strategy |
|------------|-------------------|
| A (Control) | Dense vector search only (current) |
| B | BM25 only |
| C | Ontology-based search only |
| D | Dense + BM25 (RRF) |
| E | Dense + Ontology (RRF) |
| F | BM25 + Ontology (RRF) |
| G | All three (RRF, equal weights) |
| H | All three (learned fusion weights) |

### 7.2 Metrics

| Metric | Definition |
|--------|------------|
| **Recall@K** | % of queries where at least one expected doc in top-K |
| **MRR@K** | Mean Reciprocal Rank of first relevant doc |
| **Precision@K** | % of top-K results judged relevant (LLM-as-judge) |
| **Null-rate** | % of queries returning zero results |
| **Latency p95** | 95th percentile query time |
| **Ontology coverage** | % of documents with complete ontological representation |

### 7.3 LLM-as-Judge Prompt

```
QUERY: "{query}"
DOCUMENT N: [title + full text excerpt]
Judge: RELEVANT / PARTIAL / NOT_RELEVANT — one sentence reason.
```

### 7.4 Regression Gate

Any change to retrieval must:
- Not reduce Recall@10 below baseline
- Not increase search listing p95 latency beyond 2s
- Pass LLM judge at ≥70% relevant@5 on curated queries

---

## 8. Implementation Order

1. **Define ontology schema** (`docs/ontology_search/ontology_schema.md`) — LKIF Core as base, extend with Turkish legal specifics
2. **Build ontology extraction pipeline** — LLM processes documents, extracts ontological data, stores in Neo4j
3. **Build query ontology extraction** — LLM converts user query to ontological representation
4. **Build graph matching** — Neo4j Cypher queries for ontology-based document retrieval
5. **Implement fusion** — Combine ontology + vector + BM25 results via RRF
6. **Build A/B testing framework** — Compare all strategies on eval query set
7. **Deploy to production** — Behind feature flag, gradually roll out winning strategy

---

## 9. Files to Create

| File | Purpose |
|------|---------|
| `docs/ontology_search/approach.md` | This document — problem, methods, approach, evaluation |
| `docs/ontology_search/development_plan.md` | Implementation plan and timeline |
| `docs/ontology_search/ontology_schema.md` | Detailed ontology schema (types, actors, institutions, interactions) |
| `docs/ontology_search/legal_ontologies.md` | Existing ontologies research (LKIF, LRI-Core, Akoma Ntoso, etc.) |
| `docs/ontology_search/eval_queries.jsonl` | Curated Turkish legal query set for A/B testing |

---

## 10. References

- Bench-Capon & Visser (1997) — Deep models, ontologies and legal knowledge based systems
- Breuker & Winckers (2003) — LRI-Core legal core ontology
- Hoekstra et al. (2009) — LKIF Core: Principled ontology development for the legal domain
- Lame (2001, 2004) — IR-oriented legal ontology construction
- Springer (2009) — Improving legal information retrieval using an ontological framework
- INFORMATICA (2025) — Ontology-Based Knowledge Graph Approach for Legal Queries
- Frontiers (2026) — Modeling legal ontologies with a validation-based LLM pipeline
- TrustGraph (2025) — Ontology RAG documentation
- Neo4j Ontology Graph Specification (2025) — Property graph ontology standards
- Liquid Legal Institute — Legal Ontologies resource list
- SKYPER (2024) — Event-aware knowledge hypergraph for legal case retrieval
- LRI-Core (2004) — Constructing a legal core ontology (UvA DARE)
