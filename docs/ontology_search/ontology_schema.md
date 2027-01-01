# LawIntel Legal Ontology Schema - Wikidata-Based Life Ontology

**Location:** `docs/ontology_search/ontology_schema.md`
**Status:** Design document — Wikidata-based life ontology with legal extensions
**Companion:** `docs/ontology_search/approach.md`, `docs/ontology_search/legal_ontologies.md`, `docs/ontology_search/development_plan.md`

---

## 1. Design Principles

**Fundamental principle:** Legal cases are about **life**, not just law. We build an **ontology of life** using existing standards, with legal concepts as a thin extension layer on top.

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                    LEGAL EXTENSION LAYER                            │
│  (LKIF Core 1.1 + LegalRuleML 1.0 - norms, acts, roles, rights)     │
├─────────────────────────────────────────────────────────────────────┤
│                    LIFE ONTOLOGY LAYER                              │
│  (Wikidata Q35120 entity hierarchy + Dublin Core metadata)          │
└─────────────────────────────────────────────────────────────────────┘
```

### Base Standards (Do Not Reinvent)

| Layer | Standard | Purpose |
|-------|----------|---------|
| **Wikidata** | Q35120 entity, P31 instance of, P279 subclass of | Base ontology of life - all concepts |
| **Dublin Core** | dcterms: namespace | Metadata for documents and entities |
| **SHACL** | Shapes Constraint Language | Validation rules for ontology graphs |
| **LKIF Core** | 158 nodes, 138 relationships | Legal extension (norms, acts, roles) |
| **LegalRuleML** | 84 nodes, 64 relationships | Legal rules (obligations, permissions, prohibitions) |

**We do NOT create our own definitions** for concepts that already exist in Wikidata, Dublin Core, or other established ontologies. We only create new definitions when a genuinely new concept is encountered that doesn't exist in any existing ontology.

---

## 2. Wikidata Base Ontology

Wikidata's ontology is built on two fundamental properties:

| Property | Wikidata ID | Purpose |
|----------|-------------|---------|
| `instance of` | P31 | Links an item to its class |
| `subclass of` | P279 | Links a class to its parent class |

The root entity is **Q35120 (entity)**. Everything in Wikidata is either:
- An **item** (Q-number) - a concept/entity
- A **property** (P-number) - a relationship between items

### Top-Level Wikidata Hierarchy

```
Q35120 (entity)
├── Q488383 (object)
│   ├── Q11344 (substance)
│   ├── Q273714 (tool)
│   └── ...
├── Q5 (human)
│   ├── Q5976591 (occupation)
│   └── ...
├── Q7187 (gene)
├── Q32951 (period of time)
├── Q165668 (television series)
└── ...
```

### Life Domain Coverage

Wikidata covers ALL areas of life:
- **Healthcare**: diseases, treatments, medications, hospitals, doctors, patients
- **Finance**: banks, investments, insurance, bankruptcy, loans, currencies
- **Psychology**: emotions, mental states, personality traits, cognitive processes
- **Science**: scientific theories, experiments, researchers, institutions
- **Engineering**: materials, structures, processes, technologies
- **Private Life**: family, relationships, personal events, housing
- **Employment**: jobs, workplaces, labor relations, occupations
- **Property**: real estate, ownership, land, buildings
- **Commerce**: companies, products, markets, trade
- **Technology**: software, hardware, algorithms, networks
- **Environment**: climate, ecosystems, pollution, geography
- **Education**: schools, degrees, subjects, academic institutions
- **Government**: agencies, laws, policies, officials
- **Military**: branches, ranks, operations, equipment

---

## 3. Dublin Core Metadata Terms

Dublin Core provides metadata properties for describing resources:

| Property | Purpose |
|----------|---------|
| `dcterms:title` | Name of the resource |
| `dcterms:description` | Summary of the resource |
| `dcterms:creator` | Entity primarily responsible for making the resource |
| `dcterms:subject` | Topic of the resource |
| `dcterms:created` | Date of creation |
| `dcterms:modified` | Date of modification |
| `dcterms:type`: Nature or genre of the resource |
| `dcterms:format`: File format, physical medium, or dimensions |
| `dcterms:identifier`: Unambiguous reference to the resource |
| `dcterms:language`: Language of the resource |
| `dcterms:relation`: Related resource |
| `dcterms:coverage`: Spatial or temporal topic |
| `dcterms:rights`: Information about rights held |

### DCMI Type Vocabulary

| Type | Description |
|------|-------------|
| `dcmitype:Text` | A resource consisting primarily of words for reading |
| `dcmitype:Image` | A visual representation |
| `dcmitype:Sound` | A resource whose content is primarily audible |
| `dcmitype:Video` | A moving image |
| `dcmitype:Dataset` | Data in a structured format |
| `dcmitype:Event` | An occurrence in place and time |
| `dcmitype:Service` | A system that provides one or more functions |

---

## 4. SHACL Shapes for Validation

SHACL defines constraints for validating RDF graphs. We use SHACL to validate that our ontology instances conform to the expected structure.

### Example SHACL Shapes

```turtle
# Document shape
ex:DocumentShape a sh:NodeShape ;
    sh:targetClass ex:Document ;
    sh:property [
        sh:path ex:id ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
    ] ;
    sh:property [
        sh:path ex:hasDomain ;
        sh:class ex:Domain ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
    ] ;
    sh:property [
        sh:path ex:hasCaseType ;
        sh:class ex:CaseType ;
        sh:minCount 0 ;
        sh:maxCount 1 ;
    ] .

# Actor shape
ex:ActorShape a sh:NodeShape ;
    sh:targetClass ex:Actor ;
    sh:property [
        sh:path ex:name ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
    ] ;
    sh:property [
        sh:path ex:type ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
    ] .
```

---

## 5. Core Primitives (Life First, Law Second)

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

**Stop point:** A case representation contains exactly these six primitives. No deeper nesting unless the LLM proposes and the schema evolves to include them.

---

## 6. Domain Hierarchy (Life Domains - Wikidata-Based)

The domain hierarchy is built from Wikidata items. Each domain maps to a Wikidata item (Q-number).

```
domain
├── healthcare           → Q14482080 (medicine)
│   ├── medical_malpractice → Q...
│   ├── patient_rights   → Q...
│   ├── hospital_liability → Q...
│   └── ...
├── finance              → Q685242 (finance)
│   ├── banking          → Q15348312 (banking)
│   ├── investment       → Q...
│   ├── insurance        → Q168672 (insurance)
│   ├── bankruptcy       → Q...
│   └── ...
├── psychology           → Q50492 (psychology)
│   ├── emotion          → Q24753332 (emotion)
│   ├── anger            → Q121364 (anger)
│   ├── hatred           → Q15799123 (hatred)
│   ├── jealousy         → Q... (jealousy)
│   ├── intent           → Q...
│   └── ...
├── private_life         → Q...
├── employment           → Q1263566 (employment)
├── property             → Q11344 (substance/property)
├── commerce             → Q483485 (commerce)
├── technology           → Q175897 (technology)
├── environment          → Q757912 (environment)
├── education            → Q11735 (education)
├── government           → Q47968373 (government)
├── military             → Q7993652 (military)
├── religion             → Q...
│   ├── freedom_of_religion
│   ├── blasphemy
│   ├── religious_discrimination
│   └── ...
├── sports               → Q...
│   ├── doping
│   ├── match_fixing
│   ├── sports_contract
│   └── ...
├── entertainment        → Q...
│   ├── defamation
│   ├── copyright
│   ├── broadcasting
│   └── ...
├── transportation       → Q...
│   ├── traffic_accident
│   ├── driving_license
│   ├── aviation
│   └── maritime
├── construction         → Q...
│   ├── building_permit
│   ├── construction_contract
│   └── zoning
├── energy               → Q...
│   ├── electricity
│   ├── gas
│   ├── oil
│   └── nuclear
├── telecommunications    → Q...
│   ├── phone
│   ├── internet
│   └── broadcasting
├── agriculture          → Q...
│   ├── farming
│   ├── livestock
│   ├── pesticides
│   └── food_safety
├── immigration          → Q...
│   ├── visa
│   ├── asylum
│   ├── deportation
│   └── citizenship
├── criminal_justice     → Q...
│   ├── arrest
│   ├── bail
│   ├── trial
│   ├── sentencing
│   └── prison
├── civil_rights         → Q...
│   ├── discrimination
│   ├── voting_rights
│   └── equal_protection
├── family_law           → Q...
│   ├── adoption
│   ├── surrogacy
│   ├── domestic_violence
│   └── child_abuse
└── ...
```
```

---

## 7. Legal Layer (Thin Layer on Top)

```
legal_layer
├── case_type       (criminal_insult, contract_dispute, ...)
├── institution     (court, prosecutor, police, ...)
├── actor           (plaintiff, defendant, lawyer, doctor, patient, ...)
├── interaction     (insult, file_lawsuit, treat, diagnose, lend, ...)
├── deontic         (obligation, permission, prohibition, liberty_right)
└── legal_statute   (TCK 126, TBK article, ...)
```

**Architecture:** The life domain (healthcare, finance, psychology, etc.) is the **base** built from Wikidata. Legal concepts (case_type, court, plaintiff, defendant) are a **thin layer** applied on top when a life event reaches the court system.

---

## 8. Relationships (Neo4j Property Graph Schema)

| Relationship | From | To | Description |
|-------------|------|-----|-------------|
| `HAS_DOMAIN` | Document | Domain | Document concerns this life domain (Wikidata item) |
| `HAS_CASE_TYPE` | Document | CaseType | Document is of this case type |
| `HAS_ACTOR` | Document | Actor | Document involves this actor |
| `HAS_INSTITUTION` | Document | Institution | Document involves this institution |
| `HAS_INTERACTION` | Document | Interaction | Document involves this interaction |
| `HAS_MENTAL_STATE` | Document | MentalState | Document exhibits this mental state |
| `INTERACTS_WITH` | Actor | Actor | Two actors are involved in same interaction |
| `ACTOR_IN_INTERACTION` | Actor | Interaction | Actor participates in this interaction |
| `INTERACTION_BY` | Interaction | Actor | Interaction performed by this actor |
| `INTERACTION_AGAINST` | Interaction | Actor | Interaction directed at this actor |
| `INTERACTION_AT` | Interaction | Institution | Interaction occurred at this institution |
| `CASE_TYPE_GOVERNED_BY` | CaseType | LegalStatute | Case type governed by this statute |
| `HAS_DEONTIC_QUALIFICATION` | CaseType | DeonticQualification | Case type has this normative qualification |
| `CITES` | Document | Document | Document cites another document |
| `FOLLOWS` | Document | Document | Document follows/appeals another document |

### Neo4j Property Graph Schema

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

// Example graph pattern:
// (d:Document)-[:HAS_DOMAIN]->(domain:Domain {name: "healthcare"})
// (d)-[:HAS_CASE_TYPE]->(case_type:CaseType {name: "criminal_insult"})
// (d)-[:HAS_ACTOR]->(actor1:Actor {name: "john_doe"})
// (d)-[:HAS_ACTOR]->(actor2:Actor {name: "mary_smith"})
// (d)-[:HAS_INTERACTION]->(i:Interaction {name: "insult"})
// (d)-[:HAS_MENTAL_STATE]->(ms:MentalState {name: "anger"})
// (d)-[:HAS_INSTITUTION]->(inst:Institution {name: "sulh_ceza_mahkemesi"})
// (actor1)-[:ACTOR_IN]->(interaction)
// (actor2)-[:ACTOR_IN]->(interaction)
// (interaction)-[:INTERACTION_BY]->(actor1)
// (interaction)-[:INTERACTION_AGAINST]->(actor2)
// (interaction)-[:INTERACTION_AT]->(institution)
// (case_type)-[:GOVERNED_BY]->(statute:LegalStatute {name: "TCK", article: "126"})
// (case_type)-[:HAS_DEONTIC]->(deontic:DeonticQualification {type: "prohibition", modality: "must_not"})
```

---

## 8. Ontology Schema File Format

The ontology schema is stored in two formats:

### 8.1 JSON-LD (for LLM context and linked data)

```json
{
  "@context": {
    "ex": "http://lawintel.org/ontology#",
    "wikidata": "http://www.wikidata.org/entity/",
    "dcterms": "http://purl.org/dc/terms/",
    "skos": "http://www.w3.org/2004/02/skos/core#"
  },
  "@graph": [
    {
      "@id": "ex:Domain/healthcare",
      "@type": ["wikidata:Q14482080", "ex:Domain"],
      "dcterms:title": "Healthcare",
      "dcterms:description": "Medical and health-related domain"
    },
    {
      "@id": "ex:MentalState/anger",
      "@type": ["wikidata:Q121364", "ex:MentalState"],
      "dcterms:title": "Anger",
      "dcterms:description": "Strong feeling of annoyance, displeasure, or hostility"
    },
    {
      "@id": "ex:Actor/plaintiff",
      "@type": ["wikidata:Q5", "ex:Actor"],
      "dcterms:title": "Plaintiff",
      "dcterms:description": "A person who brings a case against another in a court of law"
    }
  ]
}
```

### 8.2 SHACL Shapes (for validation)

SHACL shapes define constraints for validating the ontology graph:

```turtle
# Document shape
ex:DocumentShape a sh:NodeShape ;
    sh:targetClass ex:Document ;
    sh:property [
        sh:path ex:id ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
    ] ;
    sh:property [
        sh:path ex:hasDomain ;
        sh:class ex:Domain ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
    ] ;
    sh:property [
        sh:path ex:hasCaseType ;
        sh:class ex:CaseType ;
        sh:minCount 0 ;
        sh:maxCount 1 ;
    ] ;
    sh:property [
        sh:path ex:hasActor ;
        sh:class ex:Actor ;
        sh:minCount 0 ;
        sh:maxCount 5 ;  # max tags per category
    ] .

# Actor shape
ex:ActorShape a sh:NodeShape ;
    sh:targetClass ex:Actor ;
    sh:property [
        sh:path ex:name ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
    ] ;
    sh:property [
        sh:path ex:type ;
        sh:datatype xsd:string ;
        sh:minCount 1 ;
    ] .
```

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
              ├── Human review OR automated validation (SHACL shapes)
              │
              ├── Approved → Add to ontology_schema.json/OWL
              │
              └── Rejected → Log and skip
```

**Stop point enforcement:** The schema evolution process must reject proposals that go deeper than 5 levels of nesting. If a deeper pattern is genuinely needed, it must be argued as a new top-level primitive, not a sub-primitive.

### Evolution Tracking

Each document processed creates an evolution record tracking:
- `document_id`: The document that triggered the evolution
- `document_number`: Sequential processing number
- `schema_version_before`: Hash of ontology_schema.json before processing
- `schema_version_after`: Hash of ontology_schema.json after processing
- `new_concepts`: New concepts added (domain, actor, interaction, mental_state, case_type)
- `modified_concepts`: Existing concepts that were extended
- `rejected_concepts`: Concepts proposed but rejected

---

## 10. Example Ontological Representation

**Document:** Medical malpractice case (healthcare domain)

```json
{
  "@id": "ex:Document/uuid-here",
  "@type": ["ex:Document", "dcterms:Text"],
  "dcterms:title": "Medical Malpractice Case",
  "ex:lifeDomain": {"@id": "wikidata:Q14482080"},
  "ex:subdomain": "medical_malpractice",
  "ex:caseType": {
    "@id": "ex:CaseType/medical_negligence",
    "ex:family": "civil_case",
    "ex:tckArticle": "TBK 60/1"
  },
  "ex:actors": [
    {"@id": "ex:Actor/patient", "ex:type": "natural_person"},
    {"@id": "ex:Actor/doctor", "ex:type": "legal_professional"},
    {"@id": "ex:Actor/hospital", "ex:type": "legal_person"}
  ],
  "ex:institutions": [
    {"@id": "ex:Institution/state_hospital", "ex:type": "healthcare_institution"},
    {"@id": "ex:Institution/civil_court", "ex:type": "court"}
  ],
  "ex:interactions": [
    {"@id": "ex:Interaction/diagnose", "ex:type": "substantive_act"},
    {"@id": "ex:Interaction/treat", "ex:type": "substantive_act"},
    {"@id": "ex:Interaction/file_lawsuit", "ex:type": "legal_action"}
  ],
  "ex:mentalStates": [
    {"@id": "ex:MentalState/negligence", "ex:type": "intent"},
    {"@id": "ex:MentalState/trust", "ex:type": "belief"}
  ],
  "ex:deonticQualifications": [
    {"ex:type": "obligation", "ex:modality": "duty_of_care"}
  ],
  "ex:stopPoint": "type, institutions, actors, interactions, mental_states, domains",
  "ex:maxTagsPerCategory": {
    "actors": 5,
    "institutions": 5,
    "interactions": 8,
    "mental_states": 5,
    "domains": 3
  },
  "ex:maxTotalTags": 20
}
```

---

## 11. Query Ontology Extraction

When a user searches `"hakaret davaları"`, the LLM converts to:

```json
{
  "@id": "ex:Query/query-123",
  "@type": ["ex:Query"],
  "ex:queryType": "case_search",
  "ex:lifeDomain": [
    {"@id": "wikidata:Q18238764"},
    {"@id": "wikidata:Q483045"}
  ],
  "ex:caseType": "criminal_insult",
  "ex:actors": [
    {"@id": "ex:Actor/plaintiff"},
    {"@id": "ex:Actor/defendant"}
  ],
  "ex:institutions": [
    {"@id": "ex:Institution/court"}
  ],
  "ex:interactions": [
    {"@id": "ex:Interaction/insult"},
    {"@id": "ex:Interaction/file_lawsuit"}
  ],
  "ex:mentalStates": [
    {"@id": "ex:MentalState/anger"},
    {"@id": "ex:MentalState/direct_intent"}
  ],
  "ex:legalBasis": "TCK 126",
  "ex:confidence": 0.9,
  "ex:maxTags": 10
}
```

---

## 12. Files to Create Next

| File | Purpose |
|------|---------|
| `docs/ontology_search/ontology_schema.md` | This document — detailed schema |
| `docs/ontology_search/development_plan.md` | Implementation plan and timeline |
| `backend/apps/search/ontology_extract.py` | LLM-based ontology extraction from documents |
| `backend/apps/search/ontology_query.py` | Query ontology extraction and Neo4j matching |
| `backend/apps/search/ontology_fusion.py` | Fusion of ontology + vector + BM25 results |
| `docs/ontology_search/eval_queries.jsonl` | Curated query set for A/B testing (shared with semantic_search) |

---

## 13. References

- Wikidata Q35120 (entity), P31 (instance of), P279 (subclass of) — Wikidata
- Dublin Core Metadata Terms — DCMI
- SHACL Shapes Constraint Language — W3C Recommendation
- LKIF Core 1.1 (Hoekstra et al., 2009) — 158 nodes, 138 relationships
- LegalRuleML 1.0 (OASIS, 2021) — obligations, permissions, prohibitions
- Neo4j Ontology Graph Specification — property graph schema format
- TrustGraph Ontology RAG (2025) — retrieve relevant ontology subset per query