# LawIntel Legal Ontology Schema

**Location:** `docs/ontology_search/ontology_schema.md`
**Status:** Design document — top-down construction with LLM-driven evolution
**Companion:** `docs/ontology_search/approach.md`, `docs/ontology_search/legal_ontologies.md`, `docs/ontology_search/development_plan.md`

---

## 1. Design Principles

1. **Top-down construction:** We start with four top-level primitives (type, institutions, actors, interactions) and let the LLM propose extensions as documents are processed.
2. **Stop point:** Representation stops at the four primitives unless a recurring pattern justifies deeper nesting.
3. **LKIF Core base:** Upper-level concepts from LKIF Core 1.1 (norms, acts, roles, rights, powers, deontic qualifications).
4. **Turkish legal specifics:** Turkish court structure, case types, legal figures, and codes (TCK, TK, TBK, İİK).
5. **Evolvable schema:** LLM proposes schema adjustments; human or automated validation approves them.

---

## 2. Top-Level Primitives

**Critical:** Legal cases are about life, not just law. The ontology includes a fifth primitive, **DOMAIN**, capturing the life domain of the case — healthcare, finance, private_life, employment, property, commerce, technology, environment, education, government, and more. Without the domain dimension, the ontology cannot distinguish a medical malpractice case from a financial fraud case or a family dispute.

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
    ...              ...             ...             ...        employment
```

**Stop point:** A case representation contains exactly these five categories. No sub-roles (e.g., "plaintiff in capacity of heir"), no sub-conditions (e.g., "insult committed in public vs. private"), no deeper nesting, unless the LLM proposes and the schema evolves to include them.

---

## 3. Type Hierarchy (Top-Down)

### Level 1: Case Family

```
legal_case
├── criminal_case
├── civil_case
├── administrative_case
├── labor_case
├── commercial_case
├── family_case
├── constitutional_case
└── military_case
```

### Level 2: Case Type (examples)

```
criminal_case:
├── insult_case              (TCK 126)
├── theft_case               (TCK 141+)
├── assault_case             (TCK 86+)
├── fraud_case               (TCK 157+)
├── homicide_case            (TCK 81+)
├── sexual_offense_case      (TCK 102+)
├── drug_offense_case        (TCK 188+)
├── terrorism_case           (ATK)
├── forgery_case             (TCK 204+)
└── ...

civil_case:
├── contract_dispute
├── property_dispute
├── tort_case
├── divorce_case
├── custody_case
├── inheritance_case
├── debt_collection_case
├── lease_dispute
└── ...

administrative_case:
├── annulment_lawsuit        (İstıraflık)
├── full_remedy_case         (Tam Fixleme)
├── administrative_fine_case
├── expropriation_case
└── ...

labor_case:
├── dismissal_case
├── reinstatement_case       (İşe Geçme Dava)
├── wage_claim_case
├── mobbing_case
└── ...

commercial_case:
├── non_compete_case
├── partnership_dispute
├── bankruptcy_case
└── ...

family_case:
├── divorce_case
├── custody_case
├── alimony_case
├── guardianship_case
└── ...

constitutional_case:
├── individual_application   (Bireysel Başvuru)
├── norm_control_case        (Anayasa Denetimi)
└── ...
```

### Level 3: Case Subtype (optional, schema evolution only)

```
insult_case:
├── public_insult            (TCK 126/2 — public insult)
├── simple_insult            (TCK 126/1 — simple insult)
└── ...

theft_case:
├── simple_theft             (TCK 141)
├── aggravated_theft         (TCK 142+)
└── ...
```

*Subtypes are added only when the LLM identifies them as recurring patterns in >N processed documents.*

---

## 4. Institution Hierarchy

```
institution
├── court
│   ├── sulh_ceza_mahkemesi          (Criminal Court of First Instance)
│   ├── sulh_icra_mahkemesi          (Civil Court of First Instance)
│   ├── asliye_ceza_mahkemesi        (Criminal Court of First Instance - Heavy)
│   ├── asliye_icra_mahkemesi        (Civil Court of First Instance - Heavy)
│   ├── bolge_adliye_mahkemesi       (Regional Court of Appeal)
│   ├── yargitay                     (Court of Cassation)
│   ├── danistay                     (Council of State)
│   ├── aym                          (Constitutional Court)
│   ├── ticaret_mahkemesi            (Commercial Court)
├── prosecutor_office              (Cumhuriyet Başsavcılığı)
├── police                         (Polis)
├── prison                         (Cezaevi)
├── notary                         (Noter)
└── government_agency              (İdari Kurum)
```

---

## 5. Actor Hierarchy

```
actor
├── natural_person
│   ├── plaintiff              (davacı)
│   ├── defendant              (davalı)
│   ├── witness                (tanık)
│   ├── victim                 (mağdur)
│   ├── suspect                (şüpheli)
│   └── accused                (sanık)
├── legal_person
│   ├── company                (şirket)
│   ├── bank                   (banka)
│   ├── government_agency      (idari kurum)
│   ├── municipality           (belediye)
│   └── association            (dernek)
├── legal_professional
│   ├── lawyer                 (avokat)
│   ├── prosecutor             (savcı)
│   ├── judge                  (hakim)
│   ├── notary                 (noter)
│   └── court_expert           (mahkeme uzmanı)
└── ...
```

---

## 6. Interaction Hierarchy

```
interaction
├── legal_action
│   ├── file_lawsuit           (dava açma)
│   ├── appeal                 (temyiz / itiraz)
│   ├── counter_claim          (karşı dav)
│   ├── intervention           (katılma)
│   └── withdrawal             (dava geri çekme)
├── substantive_act
│   ├── insult                 (hakaret)
│   ├── breach_of_contract     (sözleşme ihlali)
│   ├── non_payment            (ödeme yapılmama)
│   ├── assault                (saldırı)
│   ├── theft                  (hırsızlık)
│   ├── fraud                  (dolandırıcılık)
│   └── ...
├── procedural_act
│   ├── hearing                (duruşma)
│   ├── evidence_submission    (delil sunumu)
│   ├── judgment               (hüküm)
│   ├── appeal_decision        (temyiz cevabı)
│   └── ...
└── deontic_qualification
    ├── obligation             (borçluluk / mükellefliyet)
    ├── permission             (izin)
    ├── prohibition            (yasak)
    └── liberty_right          (serbestlik hakkı)

### Mental State Hierarchy (from LRI-Core)

```
mental_state
├── emotion
│   ├── anger                (öfke)
│   ├── hatred               (nefret)
│   ├── jealousy             (kıskançlık)
│   ├── revenge_desire       (intikam arzusu)
│   ├── fear                 (korku)
│   └── ...
├── intent
│   ├── direct_intent        (kasıt)
│   ├── indirect_intent      (dolasık kasıt)
│   ├── negligence           (ihmal)
│   └── recklessness         (teessüf)
├── belief
│   ├── truth_belief         (doğruluk inancı)
│   ├── mistake              (hata)
│   └── ignorance            (bilginlikten yoksunluk)
├── knowledge
│   ├── actual_knowledge     (bilme)
│   └── should_have_known    (bilmesi gerekiyormuş gibi)
└── capacity
    ├── mental_capacity      (zihni yetenek)
    ├── diminished_capacity  (azaltılmış yetenek)
    └── incapacity           (yeteneklilik yokluğu)
```

*Mental states are critical for criminal intent (TCK kasıt), tort malice, and contract capacity determinations.*

### Domain Hierarchy (Life Domains)

```
domain
├── healthcare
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

---

## 7. Relationships (Neo4j Schema)

| Relationship | From | To | Description |
|-------------|------|-----|-------------|
| `HAS_CASE_TYPE` | Document | CaseType | Document is of this case type |
| `HAS_ACTOR` | Document | Actor | Document involves this actor |
| `HAS_INSTITUTION` | Document | Institution | Document involves this institution |
| `HAS_INTERACTION` | Document | Interaction | Document involves this interaction |
| `INTERACTS_WITH` | Actor | Actor | Two actors are involved in same interaction |
| `ACTOR_IN_INTERACTION` | Actor | Interaction | Actor participates in this interaction |
| `INTERACTION_INVOLVES_INSTITUTION` | Interaction | Institution | Institution is involved in this interaction |
| `CASE_TYPE_GOVERNED_BY` | CaseType | LegalStatute | Case type governed by this statute |
| `HAS_DEONTIC_QUALIFICATION` | CaseType | DeonticQualification | Case type has this normative qualification |
| `HAS_MENTAL_STATE` | Document | MentalState | Document exhibits this mental state |
| `CITES` | Document | Document | Document cites another document |
| `FOLLOWS` | Document | Document | Document follows/appeals another document |

### Neo4j Property Graph Schema (Turtle/YAML format)

```yaml
nodes:
  Document:
    properties: [id, title, full_text, esas_no, karar_no, court_chamber, decision_date, source]
    constraints: [id UNIQUE]
  CaseType:
    properties: [name, family, tck_article]
    constraints: [name UNIQUE]
  Actor:
    properties: [name, type, subtype]
    constraints: [name UNIQUE]
  Institution:
    properties: [name, type, location]
    constraints: [name UNIQUE]
  Interaction:
    properties: [name, type, subtype]
    constraints: [name UNIQUE]
  LegalStatute:
    properties: [name, article, code]
    constraints: [name UNIQUE]
  DeonticQualification:
    properties: [type, modality]
    constraints: [type UNIQUE]
  MentalState:
    properties: [name, type, subtype]
    constraints: [name UNIQUE]
  Domain:
    properties: [name, subdomain_of]
    constraints: [name UNIQUE]

relationships:
  HAS_CASE_TYPE:    (Document)-[:HAS_CASE_TYPE]->(CaseType)
  HAS_ACTOR:        (Document)-[:HAS_ACTOR]->(Actor)
  HAS_INSTITUTION:  (Document)-[:HAS_INSTITUTION]->(Institution)
  HAS_INTERACTION:  (Document)-[:HAS_INTERACTION]->(Interaction)
  INTERACTS_WITH:   (Actor)-[:INTERACTS_WITH]->(Actor)
  ACTOR_IN:         (Actor)-[:ACTOR_IN]->(Interaction)
  INVOLVES_INST:    (Interaction)-[:INVOLVES_INST]->(Institution)
  GOVERNED_BY:      (CaseType)-[:GOVERNED_BY]->(LegalStatute)
  HAS_DEONTIC:      (CaseType)-[:HAS_DEONTIC]->(DeonticQualification)
  HAS_MENTAL_STATE: (Document)-[:HAS_MENTAL_STATE]->(MentalState)
  HAS_DOMAIN:       (Document)-[:HAS_DOMAIN]->(Domain)
  CITES:            (Document)-[:CITES]->(Document)
  FOLLOWS:          (Document)-[:FOLLOWS]->(Document)
```

---

## 8. Ontology Schema File Format

The ontology schema is stored in two formats:

### 8.1 JSON (for LLM context)

```json
{
  "version": "1.0",
  "base_ontology": ["LKIF Core 1.1", "LRI-Core"],
  "primitives": ["case_type", "institutions", "actors", "interactions", "mental_states", "domains"],
  "case_types": [
    {"name": "criminal_insult", "family": "criminal_case", "tck_article": "126"},
    {"name": "contract_dispute", "family": "civil_case"},
    ...
  ],
  "actors": [
    {"name": "plaintiff", "type": "natural_person"},
    {"name": "defendant", "type": "natural_person"},
    ...
  ],
  "institutions": [
    {"name": "criminal_court", "type": "court"},
    {"name": "prosecutor_office", "type": "prosecutor"},
    ...
  ],
  "interactions": [
    {"name": "insult", "type": "substantive_act"},
    {"name": "file_lawsuit", "type": "legal_action"},
    ...
  ],
  "mental_states": [
    {"name": "anger", "type": "emotion"},
    {"name": "direct_intent", "type": "intent"},
    ...
  ],
  "domains": [
    {"name": "healthcare", "subdomains": ["medical_malpractice", "patient_rights", "hospital_liability"]},
    {"name": "finance", "subdomains": ["banking", "investment", "insurance", "bankruptcy", "loan_dispute"]},
    {"name": "private_life", "subdomains": ["marriage", "divorce", "custody", "inheritance", "privacy", "reputation"]},
    {"name": "employment", "subdomains": ["dismissal", "wage_claim", "workplace_harassment", "discrimination"]},
    {"name": "property", "subdomains": ["real_estate", "lease", "ownership", "boundary_dispute"]},
    {"name": "commerce", "subdomains": ["contract", "supply_chain", "consumer_protection", "competition"]},
    {"name": "technology", "subdomains": ["data_protection", "intellectual_property", "cybersecurity"]},
    {"name": "environment", "subdomains": ["pollution", "zoning", "natural_resources"]},
    {"name": "education", "subdomains": ["student_rights", "accreditation"]},
    {"name": "government", "subdomains": ["administrative_act", "public_procurement", "regulatory_compliance"]},
    {"name": "military", "subdomains": ["service_dispute", "disciplinary_action"]}
  ],
  "relationships": [...],
  "stop_point": "type, institutions, actors, interactions, mental_states, domains",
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

### 8.2 OWL (for formal reasoning)

The ontology is also serialized as OWL-DL for use with reasoners and SPARQL competency questions. This follows the LKIF Core 1.1 pattern of 15 modules.

---

## 9. Schema Evolution Process

```
LLM processes document
     │
     ├── Pattern matches existing schema → store ontological data
     │
     └── Pattern does NOT match → propose schema extension
              │
              ├── Store proposal in ontology_proposals table
              │
              ├── Human review OR automated validation (SPARQL competency questions)
              │
              ├── Approved → Add to ontology_schema.json/OWL
              │
              └── Rejected → Log and skip
```

**Stop point enforcement:** The schema evolution process must reject proposals that go deeper than four levels of nesting (type → sub-type → sub-sub-type). If a deeper pattern is genuinely needed, it must be argued as a new top-level primitive, not a sub-primitive.

---

## 9.5 Ontology Evolution Strategy: Per-Document Tracking

The ontology evolves **bottom-up** as documents are processed. Each document may introduce new life domain concepts that don't exist in the current schema. To track this evolution transparently, we use the following strategy:

### 9.5.1 Evolution Tracking Table

Each document processed creates an evolution record:

```
ontology_evolution_log
├── document_id (uuid)           -- the document that triggered the evolution
├── document_number (int)        -- sequential processing number
├── schema_version_before (text) -- hash of ontology_schema.json before processing
├── schema_version_after (text)  -- hash of ontology_schema.json after processing
├── new_concepts (jsonb)         -- new concepts added (domain, actor, interaction, mental_state, case_type)
├── modified_concepts (jsonb)    -- existing concepts that were extended
├── rejected_concepts (jsonb)    -- concepts proposed but rejected
├── processing_timestamp (timestamptz)
└── llm_model (text)             -- model used for extraction
```

### 9.5.2 Evolution Workflow Per Document

```
FOR EACH document:
    1. Snapshot ontology_schema.json → schema_version_before
    2. LLM processes document, extracts ontological representation
    3. IF all concepts exist in schema:
       → Store ontological data in Neo4j
       → Record evolution with new_concepts = []
    4. IF some concepts don't exist:
       → LLM proposes new concept(s)
       → Schema evolution validator evaluates proposal:
            • Does it fit existing primitives (type, institutions, actors, interactions, mental_states, domains)?
            • Is it a recurring pattern (>N documents)?
            • Does it violate stop point depth?
       → IF approved: Add to schema_version_after, store in Neo4j
       → IF rejected: Store original document with closest matching concepts, log rejection
    5. Save ontology_schema.json as schema_version_after
    6. Write evolution log entry
```

### 9.5.3 Schema Versioning

Each schema change creates a new version:

```
ontology_schema_versions
├── version_id (uuid)           -- unique version identifier
├── schema_hash (text)          -- SHA-256 of ontology_schema.json
├── document_count (int)        -- number of documents processed at this version
├── new_concepts_count (int)    -- how many concepts were added
├── created_at (timestamptz)
└── changelog (text)            -- human-readable summary of changes
```

### 9.5.4 Example Evolution Trace

**Document #1:** Medical malpractice case
```
Before: domains = [healthcare, finance, private_life, ...]
After:  domains = [healthcare, finance, private_life, ...] (no change)
Log:    document_id=uuid-1, new_concepts=[], modified=[], rejected=[]
```

**Document #42:** First cyberbullying case
```
Before: domains = [private_life, ...], interactions = [insult, file_lawsuit, ...]
After:  domains = [private_life, technology, ...], interactions = [insult, file_lawsuit, cyberbullying, ...]
Log:    document_id=uuid-42, new_concepts=[technology domain, cyberbullying interaction], 
        modified=[private_life domain], rejected=[]
```

**Document #105:** First space law case
```
Before: domains = [...technology, ...]
After:  domains = [...technology, space_law, ...]
Log:    document_id=uuid-105, new_concepts=[space_law domain], modified=[technology domain]
```

### 9.5.5 Evolution Report

At any point, we can query:

```sql
-- All schema changes over time
SELECT version_id, schema_hash, document_count, new_concepts_count, created_at, changelog
FROM ontology_schema_versions
ORDER BY created_at;

-- Which document introduced which concept
SELECT document_id, document_number, new_concepts
FROM ontology_evolution_log
WHERE new_concepts IS NOT NULL AND new_concepts != '[]'
ORDER BY document_number;

-- Rejected concepts (for review)
SELECT document_id, rejected_concepts, processing_timestamp
FROM ontology_evolution_log
WHERE rejected_concepts IS NOT NULL AND rejected_concepts != '[]'
ORDER BY processing_timestamp DESC;
```

### 9.5.6 Evolution Rules

| Rule | Description |
|------|-------------|
| **Max depth** | No concept deeper than 5 levels from root (domain → subdomain → ...) |
| **Min frequency** | New concept must appear in ≥3 documents before auto-approval |
| **No duplicates** | Same concept name cannot exist in different categories |
| **Case-insensitive matching** | Concept names normalized to lowercase for comparison |
| **Turkish normalization** | Turkish characters normalized (ı→i, ş→s, ğ→g, etc.) for matching |

---

## 9. Example Ontological Representation

**Document:** Danıştay 5. Daire E.2017/4613 K.2021/3041 (FETÖ membership case)

```json
{
  "document_id": "uuid-here",
  "case_type": {
    "name": "membership_in_terrorist_organization",
    "family": "criminal_case",
    "tck_article": "314/2"
  },
  "actors": [
    {"name": "prosecutor", "type": "legal_professional"},
    {"name": "defendant", "type": "natural_person"},
    {"name": "court", "type": "legal_professional"}
  ],
  "institutions": [
    {"name": "danistay", "type": "court"},
    {"name": "criminal_chamber_5", "type": "court_chamber"}
  ],
  "interactions": [
    {"name": "file_lawsuit", "type": "legal_action"},
    {"name": "membership", "type": "substantive_act"},
    {"name": "judgment", "type": "procedural_act"}
  ],
  "mental_states": [
    {"name": "direct_intent", "type": "intent"},
    {"name": "hatred", "type": "emotion"}
  ],
  "domains": [
    {"name": "government", "subdomains": ["public_service", "disciplinary_action"]}
  ],
  "deontic_qualifications": [
    {"type": "prohibition", "modality": "must_not"}
  ],
  "stop_point": "type, institutions, actors, interactions, mental_states, domains"
}
```

**Document:** Simple insult case (TCK 126)

```json
{
  "document_id": "uuid-here",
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
  "deontic_qualifications": [
    {"type": "prohibition", "modality": "must_not"}
  ],
  "stop_point": "type, institutions, actors, interactions, mental_states"
}
```

---

## 10. Query Ontology Extraction

When a user searches `"hakaret davaları"`, the LLM converts to:

```json
{
  "query_type": "case_search",
  "case_type": "criminal_insult",
  "actors": ["plaintiff", "defendant"],
  "institutions": ["court"],
  "interactions": ["insult", "file_lawsuit"],
  "legal_basis": "TCK 126",
  "confidence": 0.9
}
```

This representation is then matched against Neo4j using graph traversal (Phase 2 of the search pipeline).

### Tag Limit (Max N Tags)

To prevent overly broad or noisy ontology matches, the LLM is constrained to return **at most N tags per category** (default N=10). This applies to actors, institutions, interactions, and mental states. The limit:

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
    "mental_states": 5
  },
  "max_total_tags": 20
}
```

If a document genuinely has more than N relevant tags in a category, the schema evolution process can propose increasing N for that category.

---

## 11. Files to Create Next

| File | Purpose |
|------|---------|
| `docs/ontology_search/ontology_schema.md` | This document — detailed schema |
| `docs/ontology_search/development_plan.md` | Implementation plan and timeline |
| `backend/apps/search/ontology_extract.py` | LLM-based ontology extraction from documents |
| `backend/apps/search/ontology_query.py` | Query ontology extraction and Neo4j matching |
| `backend/apps/search/ontology_fusion.py` | Fusion of ontology + vector + BM25 results |
| `docs/ontology_search/eval_queries.jsonl` | Curated query set for A/B testing (shared with semantic_search) |

---

## 12. References

- LKIF Core 1.1 (Hoekstra et al., 2009) — 158 nodes, 138 relationships
- LRI-Core (Breuker & Winckers, 2003) — roles, occurrences, physical/mental/abstract concepts
- LegalRuleML 1.0 (OASIS, 2021) — obligations, permissions, prohibitions
- Neo4j Ontology Graph Specification — property graph schema format
- TrustGraph Ontology RAG (2025) — retrieve relevant ontology subset per query
