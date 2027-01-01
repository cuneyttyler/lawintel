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

## 7. Relationships (Neo4j Graph Schema)

The ontology is stored as a **connected graph** in Neo4j, not as flat database records. Every concept is a node, and every semantic relationship is an edge. This enables graph traversal queries like "find all documents where Actor A interacted with Actor B through Institution C" or "find all documents where the plaintiff felt anger toward the defendant."

### 7.1 Node Types

| Node Label | Properties | Description |
|------------|------------|-------------|
| `Document` | id, title, full_text, esas_no, karar_no, court_chamber, decision_date, source | A legal document (decision, legislation) |
| `CaseType` | name, family, tck_article | Type of legal case (criminal_insult, contract_dispute, ...) |
| `Actor` | name, type, subtype | Person or organization involved (plaintiff, defendant, doctor, bank, ...) |
| `Institution` | name, type, location | Organization involved (court, hospital, bank, police, ...) |
| `Interaction` | name, type, subtype | Action or event (insult, file_lawsuit, treat, diagnose, lend, ...) |
| `MentalState` | name, type, subtype | Mental/emotional state (anger, hatred, direct_intent, negligence, ...) |
| `Domain` | name, subdomain_of | Life domain (healthcare, finance, private_life, employment, ...) |
| `LegalStatute` | name, article, code | Legal statute (TCK 126, TBK article, ...) |
| `DeonticQualification` | type, modality | Normative qualification (obligation, permission, prohibition, ...) |

### 7.2 Relationship Types

| Relationship | From | To | Description | Example Cypher |
|-------------|------|-----|-------------|----------------|
| `HAS_DOMAIN` | Document | Domain | Document concerns this life domain | `(d)-[:HAS_DOMAIN]->(healthcare)` |
| `HAS_CASE_TYPE` | Document | CaseType | Document is of this case type | `(d)-[:HAS_CASE_TYPE]->(criminal_insult)` |
| `HAS_ACTOR` | Document | Actor | Document involves this actor | `(d)-[:HAS_ACTOR]->(plaintiff_john)` |
| `HAS_INSTITUTION` | Document | Institution | Document involves this institution | `(d)-[:HAS_INSTITUTION]->(sulh_ceza_mahkemesi)` |
| `HAS_INTERACTION` | Document | Interaction | Document involves this interaction | `(d)-[:HAS_INTERACTION]->(insult)` |
| `HAS_MENTAL_STATE` | Document | MentalState | Document exhibits this mental state | `(d)-[:HAS_MENTAL_STATE]->(anger)` |
| `ACTOR_IN` | Actor | Interaction | Actor participates in this interaction | `(plaintiff_john)-[:ACTOR_IN]->(insult)` |
| `ACTOR_VS_ACTOR` | Actor | Actor | Two actors are in conflict/interaction | `(plaintiff_john)-[:ACTOR_VS_ACTOR]->(defendant_mary)` |
| `INTERACTION_BY` | Interaction | Actor | Interaction performed by this actor | `(insult)-[:INTERACTION_BY]->(defendant_mary)` |
| `INTERACTION_AGAINST` | Interaction | Actor | Interaction directed at this actor | `(insult)-[:INTERACTION_AGAINST]->(plaintiff_john)` |
| `INTERACTION_AT` | Interaction | Institution | Interaction occurred at this institution | `(insult)-[:INTERACTION_AT]->(sulh_ceza_mahkemesi)` |
| `CASE_TYPE_GOVERNED_BY` | CaseType | LegalStatute | Case type governed by this statute | `(criminal_insult)-[:GOVERNED_BY]->(TCK_126)` |
| `HAS_DEONTIC` | CaseType | DeonticQualification | Case type has this normative qualification | `(criminal_insult)-[:HAS_DEONTIC]->(prohibition)` |
| `CITES` | Document | Document | Document cites another document | `(doc_a)-[:CITES]->(doc_b)` |
| `FOLLOWS` | Document | Document | Document follows/appeals another document | `(doc_b)-[:FOLLOWS]->(doc_a)` |

### 7.3 Neo4j Property Graph Schema (Cypher)

```cypher
// Constraints for uniqueness
CREATE CONSTRAINT document_id IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE;
CREATE CONSTRAINT case_type_name IF NOT EXISTS FOR (c:CaseType) REQUIRE c.name IS UNIQUE;
CREATE CONSTRAINT actor_name IF NOT EXISTS FOR (a:Actor) REQUIRE a.name IS UNIQUE;
CREATE CONSTRAINT institution_name IF NOT EXISTS FOR (i:Institution) REQUIRE i.name IS UNIQUE;
CREATE CONSTRAINT interaction_name IF NOT EXISTS FOR (i:Interaction) REQUIRE i.name IS UNIQUE;
CREATE CONSTRAINT mental_state_name IF NOT EXISTS FOR (m:MentalState) REQUIRE m.name IS UNIQUE;
CREATE CONSTRAINT domain_name IF NOT EXISTS FOR (d:Domain) REQUIRE d.name IS UNIQUE;
CREATE CONSTRAINT legal_statute_name IF NOT EXISTS FOR (s:LegalStatute) REQUIRE s.name IS UNIQUE;

// Example: Document with full ontology graph
// (d:Document)-[:HAS_DOMAIN]->(domain)
// (d)-[:HAS_CASE_TYPE]->(case_type)
// (d)-[:HAS_ACTOR]->(actor1)-[:ACTOR_IN]->(interaction)-[:ACTOR_IN]-(actor2)
// (d)-[:HAS_INTERACTION]->(interaction)
// (d)-[:HAS_MENTAL_STATE]->(mental_state)
// (d)-[:HAS_INSTITUTION]->(institution)
// (interaction)-[:INTERACTION_AT]->(institution)
// (case_type)-[:GOVERNED_BY]->(statute)
// (case_type)-[:HAS_DEONTIC]->(deontic)
```

### 7.4 Example Graph Pattern

A complete document embedding looks like this graph:

```
(doc:Document {id: "uuid-123"})
  -[:HAS_DOMAIN]->(:Domain {name: "private_life"})
  -[:HAS_CASE_TYPE]->(:CaseType {name: "criminal_insult", family: "criminal_case"})
  -[:HAS_ACTOR]->(:Actor {name: "john_doe", type: "natural_person"})
  -[:HAS_ACTOR]->(:Actor {name: "mary_smith", type: "natural_person"})
  -[:HAS_INTERACTION]->(:Interaction {name: "insult", type: "substantive_act"})
  -[:HAS_MENTAL_STATE]->(:MentalState {name: "anger", type: "emotion"})
  -[:HAS_INSTITUTION]->(:Institution {name: "sulh_ceza_mahkemesi", type: "court"})
  -[:HAS_MENTAL_STATE]->(:MentalState {name: "direct_intent", type: "intent"})

(john_doe:Actor)-[:ACTOR_IN]->(insult:Interaction)
(mary_smith:Actor)-[:ACTOR_IN]->(insult:Interaction)
(insult)-[:INTERACTION_BY]->(john_doe)
(insult)-[:INTERACTION_AGAINST]->(mary_smith)
(insult)-[:INTERACTION_AT]->(sulh_ceza_mahkemesi:Institution)

(case_type)-[:GOVERNED_BY]->(:LegalStatute {name: "TCK", article: "126"})
(case_type)-[:HAS_DEONTIC]->(:DeonticQualification {type: "prohibition", modality: "must_not"})
```

This graph structure enables multi-hop queries like:

```cypher
// Find all documents where Actor A insulted Actor B in a criminal court
MATCH (d:Document)-[:HAS_ACTOR]->(a1:Actor {name: "john_doe"})
MATCH (d)-[:HAS_ACTOR]->(a2:Actor {name: "mary_smith"})
MATCH (d)-[:HAS_INTERACTION]->(i:Interaction {name: "insult"})
MATCH (d)-[:HAS_INSTITUTION]->(inst:Institution {type: "court"})
RETURN d
```

```cypher
// Find all documents where someone felt anger toward someone else
MATCH (d:Document)-[:HAS_MENTAL_STATE]->(ms:MentalState {name: "anger"})
MATCH (d)-[:HAS_ACTOR]->(a1:Actor)
MATCH (d)-[:HAS_ACTOR]->(a2:Actor)
WHERE a1 <> a2
RETURN d, a1, a2
```

```cypher
// Find all healthcare-related documents where a doctor was negligent
MATCH (d:Document)-[:HAS_DOMAIN]->(dom:Domain {name: "healthcare"})
MATCH (d)-[:HAS_ACTOR]->(actor:Actor {type: "legal_professional"})
MATCH (d)-[:HAS_MENTAL_STATE]->(ms:MentalState {name: "negligence"})
RETURN d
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
