# Existing Legal Ontologies: Survey and Recommendation

**Location:** `docs/ontology_search/legal_ontologies.md`
**Status:** Research document
**Purpose:** Survey existing legal ontologies that LawIntel can use as **extensions on top of a life ontology**, rather than reinventing from scratch.

**Critical principle:** We are building an **ontology of life**, not a legal ontology. LKIF Core, LRI-Core, and other legal ontologies are **extensions** applied on top of the life ontology — they describe how the law treats life events, but they do not model life itself (healthcare, medicine, finance, psychology, science, etc.).

---

## 1. Core Legal Ontologies (Legal Layer Extensions)

### LKIF Core (Legal Knowledge Interchange Format Core)

| Attribute | Value |
|-----------|-------|
| **Origin** | ESTRELLA project (EU) |
| **Authors** | Hoekstra, Breuker, Di Bello, Boer (2009) |
| **Format** | OWL-DL + SWRL rules |
| **Modules** | 15 modules across top-level, intentional, and legal layers |
| **Nodes** | 158 |
| **Relationships** | 138 |
| **Key concepts** | Norms, acts, roles, rights, powers, deontic qualifications, legal persons, documents |
| **License** | Open |
| **Role in LawIntel** | **Legal extension layer** — normative concepts applied on top of the life ontology |

**Relevance to LawIntel:** LKIF Core provides the legal vocabulary (norms, acts, roles, rights, powers) that describes how the law treats life events. It is applied **on top of** the life ontology, not as the base.

**Source:** https://researchcollaborations.elsevier.com/en/publications/lkif-core-principled-ontology-development-for-the-legal-domain

### LRI-Core (Legal Role and Information Core)

| Attribute | Value |
|-----------|-------|
| **Origin** | Breuker & Winckers (2003), University of Amsterdam |
| **Key categories** | Physical concepts, mental concepts, abstract concepts, roles, occurrences (events/situations) |
| **Best for** | Modeling what can happen to objects, legal roles, events and situations |
| **Used in** | e-Court project (Dutch criminal law) |
| **License** | Open |
| **Role in LawIntel** | **Legal extension layer** — legal roles and events applied on top of the life ontology |

**Relevance to LawIntel:** LRI-Core's categories (roles, occurrences) map to our actor/interaction primitives. Critically, LRI-Core includes **mental concepts** (anger, hatred, intent, belief) — essential for legal cases where psychological state matters. Applied as a legal extension on top of the life ontology.

**Source:** https://www.dare.uva.nl/id/7527d8ca-044e-4dbf-8a66-9f25ce116b06

### FOLaw (Functional Ontology of Law)

| Attribute | Value |
|-----------|-------|
| **Origin** | Valente & Breuker (1995, 1999) |
| **Key concept** | Law as a control system of social behaviours |
| **Best for** | Epistemological framework for legal reasoning; dependencies between types of knowledge |
| **Limitation** | More of an epistemological framework than an operational ontology |

**Relevance to LawIntel:** Provides theoretical grounding but not directly usable as an operational schema. Reference only.

**Source:** https://link.springer.com/journal/10506

---

## 2. Document & Legislation Standards (Legal Layer)

### Akoma Ntoso

| Attribute | Value |
|-----------|-------|
| **Origin** | OASIS standard (2018) |
| **Format** | XML |
| **Purpose** | Structure for parliamentary, legislative, and judicial documents |
| **Key elements** | Chapters, sections, articles, items, reasons, citations, versions, institutional metadata |
| **Best for** | Document structure markup; citation graph; legislation version management |

**Relevance to LawIntel:** Turkish court decisions and legislation can be structured using Akoma Ntoso elements. Provides the document skeleton that our ontology nodes attach to.

**Source:** https://www.akoma ntoso.org (OASIS standard)

### ELI (European Legislation Identifier)

| Attribute | Value |
|-----------|-------|
| **Origin** | EU |
| **Purpose** | Stable identifiers for legislation versions |
| **Best for** | Linking to specific law versions; citation stability |

**Relevance to LawIntel:** Use ELI-style identifiers for Turkish legislation referenced in court decisions.

**Source:** https://eur-lex.europa.eu/eli-register/eli.html

### CEN MetaLex

| Attribute | Value |
|-----------|-------|
| **Origin** | CEN Workshop Agreement (2010) |
| **Format** | XML |
| **Purpose** | Open interchange format for legal resources |
| **Best for** | Cross-system exchange of legal sources and citations |

**Relevance to LawIntel:** Alternative to Akoma Ntoso for document interchange if needed.

**Source:** https://www.cen.eu/workshop/Metalex/

---

## 3. Legal Rule Markup (Legal Layer)

### LegalRuleML (OASIS Standard 1.0, 2021)

| Attribute | Value |
|-----------|-------|
| **Format** | XML Schema, Relax NG, RuleML |
| **Purpose** | Machine-processable legal norms and rules |
| **Key concepts** | Obligations, permissions, prohibitions, defeasible strengths, overrides, sources, authorities, jurisdictions, actors, times |
| **Nodes** | 84 |
| **Relationships** | 64 |
| **Best for** | Encoding prescriptive aspects of law; rule interchange |

**Relevance to LawIntel:** Useful for encoding Turkish legal norms (TCK articles, etc.) that court decisions reference. Complements LKIF Core's normative concepts. Applied as legal extension on top of life ontology.

**Source:** https://ruleml.org/1.0/legalruleml/

---

## 4. Modern Implementations

### Neo4j Legal Ontology Graph Specifications

| Attribute | Value |
|-----------|-------|
| **Origin** | Neo4j (Liquid Legal Institute) |
| **Formats** | Turtle, YAML (Ontology Graph Specification) |
| **Available ontologies** | LKIF Core 1.1 (158 nodes, 138 relationships), LegalRuleML 1.0 (84 nodes, 64 relationships) |
| **Best for** | Property graph storage in Neo4j; Cypher queries; vector + graph hybrid |

**Relevance to LawIntel:** Provides ready-to-import Neo4j graph specs for LKIF Core and LegalRuleML. This is the most practical path for LawIntel since we plan to store ontology data in Neo4j. These are legal extensions imported on top of the life ontology.

**Source:** https://github.com/Liquid-Legal-Institute/Legal-Ontologies

### TrustGraph Ontology RAG

| Attribute | Value |
|-----------|-------|
| **Origin** | TrustGraph (2025+) |
| **Approach** | Retrieval on ontology itself to select relevant subset per chunk being processed |
| **Best for** | Domains with well-defined structures (legal, medical, financial); consistent extraction across documents |

**Relevance to LawIntel:** Provides the pattern for not flooding the LLM context with the full ontology — retrieve only relevant ontology subsets per query.

**Source:** https://docs.trustgraph.ai/learn/retrieval

---

## 5. Turkish Legal Context

There is no widely adopted Turkish legal ontology in open standards. LawIntel will need to:

1. **Build the life ontology from the bottom up** using ~2.6M+ documents — each document teaches the system about healthcare, medicine, finance, psychology, science, and more
2. **Apply LKIF Core** as the legal extension layer (norms, acts, roles, rights, powers)
3. **Extend with Turkish-specific legal concepts:**
   - Turkish court structure (Sulh Ceza Mahkemesi, Yargıtay, Danıştay, AYM)
   - Turkish case types (dava,ักษه, itiraz, temyiz)
   - Turkish legal figures (davacı, davalı, avokat, savcı, hakim)
   - Turkish legal codes (TCK, TK, TBK, İİK, etc.)
4. **Store in Neo4j** using the Neo4j Ontology Graph Specification format

---

## 6. Recommendation: Architecture

| Layer | Standard | How to Use |
|-------|----------|------------|
| **Base ontology** | **Life domains** (built from 2.6M+ documents) | Healthcare, medicine, finance, psychology, science, private life, employment, commerce, etc. |
| **Upper ontology** | LKIF Core 1.1 | **Extension layer** — norms, acts, roles, rights, powers, deontic qualifications applied on top of life ontology |
| **Legal rules** | LegalRuleML 1.0 | **Extension layer** — encode TCK articles and normative statements referenced in decisions |
| **Document structure** | Akoma Ntoso | Structure court decisions and legislation for citation graph |
| **Legislation IDs** | ELI | Stable identifiers for Turkish legislation |
| **Graph storage** | Neo4j Ontology Graph Spec | Property graph schema in Neo4j; life ontology as base, LKIF Core + LegalRuleML as extension |

**Implementation decision:** Start with a minimal life ontology built from document processing. Import LKIF Core 1.1 + LegalRuleML 1.0 into Neo4j using the Neo4j Ontology Graph Specification as the legal extension layer. Extend with Turkish legal concepts and new life domain concepts as documents are processed and the LLM proposes schema adjustments.

---

## 8. Files to Reference

| File | Purpose |
|------|---------|
| `docs/ontology_search/approach.md` | Overall approach, multi-phased search, Graph-RAG integration |
| `docs/ontology_search/ontology_schema.md` | Detailed LawIntel ontology schema (life-first, legal-extensions-on-top) |
| `docs/ontology_search/development_plan.md` | Implementation plan (to be created) |
| `docs/semantic_search/approach.md` | Companion semantic search approach |

---

## 9. References

- Hoekstra et al. (2009) — LKIF Core: Principled ontology development for the legal domain
- Breuker & Winckers (2003) — LRI-Core legal core ontology
- Valente & Breuker (1995) — FOLaw: Functional Ontology of Law
- Breuker (2007) — LRI-Core in e-Court project (Dutch criminal law)
- OASIS LegalRuleML 1.0 (2021) — Legal Rule Markup Language
- OASIS Akoma Ntoso 1.0 (2018) — Legal document XML standard
- EU ELI — European Legislation Identifier
- CEN MetaLex CWA 15710:2010 — Legal resource interchange format
- Neo4j Ontology Graph Specification — Property graph ontology standards
- Liquid Legal Institute — Legal Ontologies resource list (GitHub)
- TrustGraph Ontology RAG documentation (2025)