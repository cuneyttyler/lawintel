# Existing Legal Ontologies: Survey and Recommendation

**Location:** `docs/ontology_search/legal_ontologies.md`
**Status:** Research document
**Purpose:** Survey existing legal ontologies that LawIntel can use or extend, rather than reinventing from scratch.

---

## 1. Core Legal Ontologies (Foundational)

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
| **Best for** | Upper-level legal concepts; normative reasoning (obligations, permissions, prohibitions) |

**Relevance to LawIntel:** LKIF Core is the most mature foundational legal ontology. It provides the upper model for legal concepts that all domain-specific ontologies can extend. We should use LKIF Core as our **upper ontology** and extend it with Turkish legal specifics.

**Source:** https://researchcollaborations.elsevier.com/en/publications/lkif-core-principled-ontology-development-for-the-legal-domain

### LRI-Core (Legal Role and Information Core)

| Attribute | Value |
|-----------|-------|
| **Origin** | Breuker & Winckers (2003), University of Amsterdam |
| **Key categories** | Physical concepts, mental concepts, abstract concepts, roles, occurrences (events/situations) |
| **Best for** | Modeling what can happen to objects, legal roles, events and situations |
| **Used in** | e-Court project (Dutch criminal law) |
| **License** | Open |

**Relevance to LawIntel:** LRI-Core's four main categories map well to our top-level primitives: actors (roles), institutions (organizations), interactions (occurrences/events), and states of affairs. The Dutch criminal law application shows it works for court decision retrieval.

**Source:** https://www.dare.uva.nl/id/7527d8ca-044e-4dbf-8a66-9f25ce116b06

### FOLaw (Functional Ontology of Law)

| Attribute | Value |
|-----------|-------|
| **Origin** | Valente & Breuker (1995, 1999) |
| **Key concept** | Law as a control system of social behaviours |
| **Best for** | Epistemological framework for legal reasoning; dependencies between types of knowledge |
| **Limitation** | More of an epistemological framework than an operational ontology; limited reuse |

**Relevance to LawIntel:** Provides theoretical grounding but not directly usable as an operational schema. Reference only.

**Source:** https://link.springer.com/journal/10506

---

## 2. Document & Legislation Standards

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
| **Purpose** | Open interchange format for legal and legislative resources |
| **Best for** | Cross-system exchange of legal sources and citations |

**Relevance to LawIntel:** Alternative to Akoma Ntoso for document interchange if needed.

**Source:** https://www.cen.eu/workshop/Metalex/

---

## 3. Legal Rule Markup

### LegalRuleML (OASIS Standard 1.0, 2021)

| Attribute | Value |
|-----------|-------|
| **Format** | XML Schema, Relax NG, RuleML |
| **Purpose** | Machine-processable legal norms and rules |
| **Key concepts** | Obligations, permissions, prohibitions, defeasible strengths, overrides, sources, authorities, jurisdictions, actors, times |
| **Nodes** | 84 |
| **Relationships** | 64 |
| **Best for** | Encoding prescriptive aspects of law; rule interchange |

**Relevance to LawIntel:** Useful for encoding Turkish legal norms (TCK articles, etc.) that court decisions reference. Complements LKIF Core's normative concepts.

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

**Relevance to LawIntel:** Provides ready-to-import Neo4j graph specs for LKIF Core and LegalRuleML. This is the most practical path for LawIntel since we plan to store ontology data in Neo4j.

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

1. **Adopt LKIF Core** as the upper ontology (14 modules, OWL-DL)
2. **Extend with Turkish-specific concepts:**
   - Turkish court structure (Sulh Ceza Mahkemesi, Asliye Ceza Mahkemesi, Bölge Adliye Mahkemesi, Yargıtay, Danıştay, AYM)
   - Turkish case types (dava,ักษه, itiraz, temyiz)
   - Turkish legal figures (davacı, davalı, avokat, savcı, hakim)
   - Turkish legal codes (TCK, TK, TBK, İİK, etc.)
3. **Store in Neo4j** using the Neo4j Ontology Graph Specification format

---

## 6. Recommendation: What to Use and Extend

| Layer | Standard | How to Use |
|-------|----------|------------|
| **Upper ontology** | LKIF Core 1.1 | Base concepts: norms, acts, roles, rights, powers, deontic qualifications |
| **Legal rules** | LegalRuleML 1.0 | Encode TCK articles and normative statements referenced in decisions |
| **Document structure** | Akoma Ntoso | Structure court decisions and legislation for citation graph |
| **Graph storage** | Neo4j Ontology Graph Spec | Property graph schema in Neo4j; import LKIF Core + LegalRuleML as Turtle |
| **Query-time extraction** | TrustGraph pattern | Retrieve relevant ontology subset per query; don't flood LLM context |

**Implementation decision:** Start with LKIF Core 1.1 + LegalRuleML 1.0 imported into Neo4j using the Neo4j Ontology Graph Specification. Extend with Turkish legal concepts as documents are processed and the LLM proposes schema adjustments.

---

## 7. Files to Reference

| File | Purpose |
|------|---------|
| `docs/ontology_search/approach.md` | Overall approach, multi-phased search, Graph-RAG integration |
| `docs/ontology_search/ontology_schema.md` | Detailed LawIntel ontology schema (to be created) |
| `docs/ontology_search/development_plan.md` | Implementation plan (to be created) |
| `docs/semantic_search/approach.md` | Companion semantic search approach |

---

## 8. References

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
