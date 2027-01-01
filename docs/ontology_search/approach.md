# Ontology-Based Legal Search: Problem, Methods, and Approach

**Location:** `docs/ontology_search/approach.md`
**Status:** Design document
**Companion:** `docs/ontology_search/development_plan.md`, `docs/ontology_search/ontology_schema.md`, `docs/ontology_search/legal_ontologies.md`, `docs/semantic_search/approach.md`

---

## 1. Problem Statement

Users enter short, natural-language legal queries (e.g. `"hakaret davaları"` — "insult lawsuits") and expect relevant decisions from a corpus where individual documents routinely contain **10s of thousands of tokens**.

**Fundamental principle:** Legal cases are about **life**, not just law. A case can be about healthcare, medicine, finance, psychology, science, engineering, private life, family, employment, property, commerce, technology, environment, government, or any other domain of human experience. The law is just the lens through which these life events are adjudicated.

**Therefore:** We are building an **ontology of life**, not a legal ontology. Legal concepts (case type, court, plaintiff, defendant) are a thin layer on top of a rich life ontology that covers every domain of human experience. We have ~2.6M+ documents to build this extensive ontology from — each document is a data point that teaches the system about some area of life.

Semantic search alone on whole-document embeddings fails because:

| Issue | What happens |
|-------|--------------|
| **Vector dilution** | A 120k-character document compressed into one 1024-d vector loses passage-level signal |
| **Query brevity** | A 2-token query has no disambiguating context; cosine distance cannot separate relevant from topically-adjacent |
| **Vocabulary mismatch** | Query term `"hakaret"` may not appear verbatim; relevant documents use synonyms or related concepts |
| **No structural reasoning** | Vector similarity cannot answer "cases where a bank sued a debtor for non-payment" — it only matches similar text |
| **Domain blindness** | A purely legal ontology misses the life domains (healthcare, finance, psychology, science) that give context to legal disputes |

Observed failure mode: querying `"hakaret davaları"` returns Danıştay FETÖ cases at distance ~0.32 — topically adjacent (public law, criminal procedure) but substantively unrelated to insult offenses.

---

## 2. Challenges Specific to Life Ontology Search

### 2.1 The "stop point" problem
A life event can be detailed indefinitely: actor → role → capacity → action → intention → consequence → remedy → appeal → enforcement. **There must be a defined stop point** for how deeply a case representation is detailed, or ontology construction never terminates. With 2.6M+ documents, the ontology will grow organically — each document may introduce new life domain concepts that need to be integrated.

### 2.2 Schema evolution from the bottom up
The ontology of life is vast and open-ended. New life domains emerge as documents are processed. The ontology must be **evolvable**: an LLM processing documents should be able to propose new life domain concepts (new diseases, financial instruments, psychological states, scientific phenomena) that are reviewed and incorporated. We do **not** start with a fixed schema — we start with a minimal core and let the documents teach us what exists.

### 2.3 Turkish legal specifics
Agglutination (`davada`, `davayı`, `davalılar`), diacritics (`ş`, `ğ`, `ı`, `ö`, `ü`, `ç`), and legal synonyms (`hakaret` vs. `onur`, `namus`, `kıskançlık`) all complicate both ontology extraction and query matching. Life domain terms in Turkish (medical diagnoses, financial instruments, psychological states) present the same challenges.

### 2.4 Storage and query complexity
Ontology data stored in a graph database (Neo4j) adds infrastructure complexity. Multi-hop graph queries are powerful but slower than single-vector lookups. With millions of life domain concepts, the system must balance graph traversal depth with query latency.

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
| **LRI-Core** (Breuker & Winckers, 2003) | Core ontology covering physical, mental, abstract concepts; roles; occurrences (events/situations) | Manual construction; focused on legal domain, not life domains |
| **LKIF-Core** (Hoekstra et al., 2009) | 15-module OWL ontology: norms, acts, roles, rights, powers, deontic qualifications | Heavy formalism; legal-domain-centric, hard to extend for life domains |
| **FOLaw** (Valente, 1995) | Functional ontology of law as control system of social behavior | Epistemological framework, not operational ontology |
| **OntoLaw** (CEAI, 2008) | Ontology-based legal management and retrieval | Domain-specific; limited to criminal law hearing documents |
| **Lame (2001, 2004)** | IR-oriented legal ontology construction using NLP techniques | Manual NLP pipeline; limited automation |

**Key finding (Springer, 2009):** "Empirical results demonstrate that ontology-based searches generate significantly better results than traditional search methods."

**Important:** Early legal ontologies (LRI-Core, LKIF-Core) were designed as **legal-domain ontologies**. They model norms, acts, roles, and legal procedures — but they do **not** model the life domains that legal cases are about (healthcare, medicine, finance, psychology, science, engineering). LawIntel's approach inverts this: we start with an ontology of **life**, and layer legal concepts on top.

### 3.2 LLM-Era: Ontology + RAG

| Approach | Key idea | Advantages |
|----------|----------|------------|
| **TrustGraph Ontology RAG** (2025+) | Retrieval on ontology itself to select relevant subset per chunk | Consistent extraction; schema-guided precision |
| **TrustGraph / Neo4j Graph RAG** (2025+) | Entity-relationship extraction via LLM → Neo4j property graph + vector index | Multi-hop reasoning; explainable relationships |
| **Frontiers (2026)** | Validation-based LLM pipeline: SPARQL competency questions validate ontology | Semi-autonomous translation of legal norms to ontological models |
| **INFORMATICA (2025)** | Ontology-based knowledge graph for legal queries | Outperforms state-of-the-art NLP and LLMs without domain knowledge |
| **SKYPER (2024)** | Event-aware knowledge hypergraph in hyperbolic space | Captures event hierarchy; avoids vocabulary mismatch |

### 3.3 Technical Standards (Legal Layer — Applied on Top of Life Ontology)

| Standard | Purpose | Role in LawIntel |
|----------|---------|------------------|
| **LKIF Core 1.1** | Core legal ontology: norms, legal sources, rights, powers, persons, roles, acts | **Extension layer** — legal concepts applied on top of life ontology |
| **LegalRuleML 1.0** | Legal rules: obligations, permissions, prohibitions, defeasible strengths | **Extension layer** — normative statements about life events |
| **Akoma Ntoso** | XML standard for legislation, judgments, legal documents | Document structure for court decisions |
| **ELI** | European Legislation Identifier — stable identifiers for legislation | Stable references to Turkish law versions |
| **CEN MetaLex** | Open XML interchange format for legal resources | Legal source interchange |

**Architecture decision:** LKIF Core, LegalRuleML, and related standards are **legal extensions** — they describe how the law treats life events. They are NOT the base ontology. The base ontology is built from life domains discovered in the 2.6M+ documents.

### 3.4 Graph-RAG Integration

Graph-RAG (Graph-Augmented Retrieval-Augmented Generation) is not a separate retrieval path — it is the **execution engine** that makes ontology-based search practical at scale. In LawIntel's architecture, Graph-RAG sits between the ontology data layer and the fusion layer:

| Graph-RAG Component | Role in LawIntel |
|---------------------|------------------|
| **Neo4j property graph** | Stores document-ontology relationships (Document→Domain, Document→CaseType, Document→Actor, Document→Interaction, etc.) as a queryable graph |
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

The user's query is converted to an ontological representation by an LLM, given the current **life ontology schema** as context.

**Input:** `"hakaret davaları"` (insult lawsuits)
**LLM output (ontological representation):**
```json
{
  "query_type": "case_search",
  "life_domain": ["private_life", "criminal_justice"],
  "case_type": "criminal_insult",
  "actors": ["plaintiff", "defendant"],
  "institutions": ["court", "prosecutor"],
  "interactions": ["insult", "file_lawsuit"],
  "mental_states": ["anger", "direct_intent"],
  "legal_basis": "TCK Article 126",
  "outcome": "acquittal_or_conviction"
}
```

The LLM is given:
- The current **life ontology schema** (life domains, concepts, relationships)
- Legal concepts (case type, court, plaintiff, defendant) as a thin layer on top
- Competency questions (what the ontology should be able to answer)
- Instructions to propose new life domain concepts if the query doesn't fit

### Phase 2: Ontology-Based Semantic Search

The query's ontological representation is matched against previously processed documents' ontological data stored in Neo4j.

**Matching strategy:**
- Match on `life_domain` (healthcare, finance, private_life, etc.)
- Match on `case_type` (criminal_insult, contract_dispute, etc.)
- Partial match on `actors` (overlap of actor types)
- Partial match on `institutions` (overlap of institution types)
- Partial match on `interactions` (overlap of interaction types)
- Partial match on `mental_states` (overlap of emotional/intentional states)
- Graph traversal: find documents where actors interact in similar ways within the same life domain

**Example Cypher query:**
```cypher
MATCH (d:Document)-[:HAS_DOMAIN]->(dom:Domain {name: 'private_life'})
MATCH (d)-[:HAS_CASE_TYPE]->(ct:CaseType {name: 'criminal_insult'})
MATCH (d)-[:HAS_ACTOR]->(a:Actor)
MATCH (d)-[:HAS_INTERACTION]->(i:Interaction)
WHERE a.type IN ['plaintiff', 'defendant']
  AND i.type IN ['insult', 'file_lawsuit']
RETURN d, count(*) as relevance_score
ORDER BY relevance_score DESC
LIMIT 20
```

**Stop point:** The ontology representation stops at six primitives — type, institutions, actors, interactions, mental_states, domains. No deeper nesting unless the LLM proposes and the schema evolves to include it.

### Phase 3: Regular Vector-Based Search

Standard Qwen3-Embedding-0.6B cosine similarity search on document chunks or whole documents, as implemented in `docs/semantic_search/approach.md`.

### Phase 4: BM25-Based Search

PostgreSQL FTS with Turkish `tsvector` + GIN index, as planned in `docs/development_plan.md Phase A`.

### Phase 5: Result Fusion

Five result lists are combined using multiple strategies:

| Strategy | Formula | Best for |
|----------|---------|----------|
| **Reciprocal Rank Fusion (RRF)** | `score = sum(1 / (k + rank))`, k=60 | General purpose; no score calibration needed |
| **Weighted sum** | `score = w1*ontology + w2*vector + w3*bm25` | When one signal is known to be more reliable |
| **Condorcet / Borda count** | Rank-based voting across all three | Robust to outliers |
| **Learned fusion** | ML model trained on A/B test feedback | Production; requires labeled data |

**Default:** RRF with equal weights, tunable via A/B testing.

---

## 5. Ontology Schema: Bottom-Up Construction from Life Documents

**Fundamental principle:** We are **not** starting with a fixed legal ontology. We are building an **ontology of life** from the bottom up, using the ~2.6M+ documents as our training data. Each document teaches the system about some area of life — healthcare, medicine, finance, psychology, science, engineering, and more.

### 5.1 Core Primitives (Life First, Law Second)

```
┌─────────────────────────────────────────────────────────────────────┐
│                          LEGAL CASE                                 │
├──────────────┬──────────────┬──────────────┬────────────┬─────────┤
│   TYPE       │ INSTITUTIONS │   ACTORS     │ INTERACTIONS │ DOMAIN│
│ (case kind)  │ (where/by    │ (who is      │ (what      │ (life   │
│              │  whom)       │  involved)   │ happened)  │ domain) │
└──────────────┴──────────────┴──────────────┴────────────┴─────────┘
         │              │              │              │         │
         ▼              ▼              ▼              ▼         ▼
    criminal_insult  criminal_court  plaintiff       insult    healthcare
    contract_dispute prosecutor       defendant       file_lawsuit finance
    annulment_lawsuit court_of_cassation lawyer       breach_of_contract private_life
    ...              ...             ...             ...        medicine
```

**Stop point:** A case representation contains exactly these six primitives. No deeper nesting unless the LLM proposes and the schema evolves to include it.

### 5.2 Domain Hierarchy (Life Domains — The Base)

The domain hierarchy is **not fixed**. It grows as documents are processed. Initial domains include:

```
domain
├── healthcare
│   ├── medicine
│   │   ├── diagnosis
│   │   ├── treatment
│   │   ├── medication
│   │   ├── surgery
│   │   └── ...
│   ├── medical_malpractice
│   ├── patient_rights
│   ├── hospital_liability
│   ├── pharmaceutical_liability
│   └── ...
├── finance
│   ├── banking
│   ├── investment
│   ├── insurance
│   ├── bankruptcy
│   ├── loan_dispute
│   └── ...
├── psychology
│   ├── emotion
│   │   ├── anger
│   │   ├── hatred
│   │   ├── jealousy
│   │   ├── fear
│   │   └── ...
│   ├── mental_state
│   │   ├── intent
│   │   ├── belief
│   │   ├── knowledge
│   │   └── ...
│   ├── capacity
│   │   ├── mental_capacity
│   │   ├── diminished_capacity
│   │   └── ...
│   └── ...
├── private_life
│   ├── marriage
│   ├── divorce
│   ├── custody
│   ├── inheritance
│   ├── privacy
│   ├── reputation
│   └── ...
├── employment
│   ├── dismissal
│   ├── wage_claim
│   ├── workplace_harassment
│   ├── discrimination
│   └── ...
├── property
│   ├── real_estate
│   ├── lease
│   ├── ownership
│   ├── boundary_dispute
│   └── ...
├── commerce
│   ├── contract
│   ├── supply_chain
│   ├── consumer_protection
│   ├── competition
│   └── ...
├── technology
│   ├── data_protection
│   ├── intellectual_property
│   ├── cybersecurity
│   └── ...
├── environment
│   ├── pollution
│   ├── zoning
│   ├── natural_resources
│   └── ...
├── education
│   ├── student_rights
│   ├── accreditation
│   └── ...
├── government
│   ├── administrative_act
│   ├── public_procurement
│   ├── regulatory_compliance
│   └── ...
└── military
    ├── service_dispute
    ├── disciplinary_action
    └── ...
```

*Legal cases arise from all areas of life. The domain dimension is essential — without it, the ontology cannot distinguish a healthcare malpractice case from a financial fraud case or a family dispute. Each domain has its own vocabulary, standards of care, and regulatory framework that legal reasoning must account for.*

### 5.3 Legal Layer (Thin Layer on Top)

```
legal_layer
├── case_type       (criminal_insult, contract_dispute, ...)
├── institution     (court, prosecutor, police, ...)
├── actor           (plaintiff, defendant, lawyer, doctor, patient, ...)
├── interaction     (insult, file_lawsuit, treat, diagnose, lend, ...)
├── deontic         (obligation, permission, prohibition, liberty_right)
└── legal_statute   (TCK 126, TBK article, ...)
```

**Architecture:** The life domain (healthcare, finance, psychology, etc.) is the **base**. Legal concepts (case_type, court, plaintiff, defendant) are a **thin layer** applied on top when a life event reaches the court system.

### 5.4 Relationships (Neo4j Schema)

| Relationship | From | To | Description |
|-------------|------|-----|-------------|
| `HAS_DOMAIN` | Document | Domain | Document concerns this life domain |
| `HAS_CASE_TYPE` | Document | CaseType | Document is of this case type |
| `HAS_ACTOR` | Document | Actor | Document involves this actor |
| `HAS_INSTITUTION` | Document | Institution | Document involves this institution |
| `HAS_INTERACTION` | Document | Interaction | Document involves this interaction |
| `HAS_MENTAL_STATE` | Document | MentalState | Document exhibits this mental state |
| `INTERACTS_WITH` | Actor | Actor | Two actors are involved in same interaction |
| `ACTOR_IN_INTERACTION` | Actor | Interaction | Actor participates in this interaction |
| `INTERACTION_INVOLVES_INSTITUTION` | Interaction | Institution | Institution is involved in this interaction |
| `CASE_TYPE_GOVERNED_BY` | CaseType | LegalStatute | Case type governed by this statute |
| `HAS_DEONTIC_QUALIFICATION` | CaseType | DeonticQualification | Case type has this normative qualification |
| `CITES` | Document | Document | Document cites another document |
| `FOLLOWS` | Document | Document | Document follows/appeals another document |

---

## 6. Ontology Data Construction Pipeline

```
Document (full_text)
     │
     ▼
LLM extracts ontological representation (life-first):
     ├── life_domain      (healthcare, finance, psychology, ...)
     ├── case_type        (criminal_insult, contract_dispute, ...)
     ├── actors           (plaintiff, defendant, doctor, patient, ...)
     ├── institutions     (court, hospital, bank, ...)
     ├── interactions     (insult, file_lawsuit, treat, diagnose, ...)
     └── mental_states    (anger, intent, hatred, ...)
     │
     ▼
Neo4j graph: Document connected to all extracted nodes
     │
     ▼
OWL/JSON schema file (versioned, grows with documents)
     │
     ▼
Query time: LLM converts query to same representation
     │
     ▼
Graph matching: find documents with overlapping ontology
```

### 6.1 Schema Evolution (Bottom-Up)

When an LLM processing a document encounters a life domain concept not in the schema:
1. LLM proposes new concept (new disease, financial instrument, psychological state, scientific phenomenon)
2. Proposal is stored in `ontology_proposals` table
3. Human reviewer or automated validation approves/rejects
4. Approved additions are incorporated into `ontology_schema.json` / `ontology_schema.owl`
5. Existing documents are re-processed if the new schema applies

**Stop point enforcement:** The schema evolution process must reject proposals that go deeper than five levels of nesting. If a deeper pattern is genuinely needed, it must be argued as a new top-level primitive.

---

## 7. Example Ontological Representation

**Document:** Medical malpractice case (healthcare domain)

```json
{
  "document_id": "uuid-here",
  "life_domain": "healthcare",
  "subdomain": "medical_malpractice",
  "case_type": {
    "name": "medical_negligence",
    "family": "civil_case",
    "tck_article": "TBK 60/1"
  },
  "actors": [
    {"name": "patient", "type": "natural_person"},
    {"name": "doctor", "type": "legal_professional"},
    {"name": "hospital", "type": "legal_person"}
  ],
  "institutions": [
    {"name": "state_hospital", "type": "healthcare_institution"},
    {"name": "civil_court", "type": "court"}
  ],
  "interactions": [
    {"name": "diagnose", "type": "substantive_act"},
    {"name": "treat", "type": "substantive_act"},
    {"name": "file_lawsuit", "type": "legal_action"},
    {"name": "judgment", "type": "procedural_act"}
  ],
  "mental_states": [
    {"name": "negligence", "type": "intent"},
    {"name": "trust", "type": "belief"}
  ],
  "deontic_qualifications": [
    {"type": "obligation", "modality": "duty_of_care"}
  ],
  "stop_point": "type, institutions, actors, interactions, mental_states, domains"
}
```

**Document:** Simple insult case (TCK 126)

```json
{
  "document_id": "uuid-here",
  "life_domain": "private_life",
  "subdomain": "reputation",
  "case_type": {
    "name": "criminal_insult",
    "family": "criminal_case",
    "tck_article": "126"
  },
  "actors": [
    {"name": "plaintiff", "type": "natural_person"},
    {"name": "defendant", "type": "natural_person"}
  ],
  "institutions": [
    {"name": "sulh_ceza_mahkemesi", "type": "court"}
  ],
  "interactions": [
    {"name": "insult", "type": "substantive_act"},
    {"name": "file_lawsuit", "type": "legal_action"},
    {"name": "judgment", "type": "procedural_act"}
  ],
  "mental_states": [
    {"name": "anger", "type": "emotion"},
    {"name": "direct_intent", "type": "intent"}
  ],
  "domains": [
    {"name": "private_life", "subdomains": ["reputation"]}
  ],
  "deontic_qualifications": [
    {"type": "prohibition", "modality": "must_not"}
  ],
  "stop_point": "type, institutions, actors, interactions, mental_states, domains"
}
```

---

## 8. Query Ontology Extraction

When a user searches `"hakaret davaları"`, the LLM converts to:

```json
{
  "query_type": "case_search",
  "life_domain": ["private_life", "criminal_justice"],
  "case_type": "criminal_insult",
  "actors": ["plaintiff", "defendant"],
  "institutions": ["court"],
  "interactions": ["insult", "file_lawsuit"],
  "mental_states": ["anger", "direct_intent"],
  "legal_basis": "TCK 126",
  "confidence": 0.9,
  "max_tags": 10
}
```

This representation is then matched against Neo4j using graph traversal (Phase 2 of the search pipeline).

### Tag Limit (Max N Tags)

To prevent overly broad or noisy ontology matches, the LLM is constrained to return **at most N tags per category** (default N=10). This applies to actors, institutions, interactions, mental_states, and domains. The limit:

- **Prevents over-tagging** — an LLM might otherwise list every possible actor type in a complex case
- **Keeps graph queries bounded** — Neo4j queries with too many OR conditions become slow
- **Improves precision** — only the most salient tags are used for matching

The LLM is instructed to rank tags by salience and truncate to N. The value of N is configurable per category:

```json
{
  "max_tags_per_category": {
    "actors": 5,
    "institutions": 5,
    "interactions": 8,
    "mental_states": 5,
    "domains": 3
  },
  "max_total_tags": 20
}
```

If a document genuinely has more than N relevant tags in a category, the schema evolution process can propose increasing N for that category.

---

## 9. Files to Create Next

| File | Purpose |
|------|---------|
| `docs/ontology_search/ontology_schema.md` | This document — detailed schema |
| `docs/ontology_search/development_plan.md` | Implementation plan and timeline |
| `backend/apps/search/ontology_extract.py` | LLM-based ontology extraction from documents |
| `backend/apps/search/ontology_query.py` | Query ontology extraction and Neo4j matching |
| `backend/apps/search/ontology_fusion.py` | Fusion of ontology + vector + BM25 results |
| `docs/ontology_search/eval_queries.jsonl` | Curated query set for A/B testing (shared with semantic_search) |