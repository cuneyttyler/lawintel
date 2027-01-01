#!/usr/bin/env python3
"""
Import legal ontology (LKIF Core + LegalRuleML concepts) into Neo4j.

This creates the legal extension layer on top of the life ontology.
Since LKIF Core TTL files aren't readily available via direct URL,
we create the core legal concepts directly using Cypher.
"""

import os
import sys
from neo4j import GraphDatabase

# Neo4j connection
NEO4J_URI = os.environ.get('NEO4J_URI', 'bolt://144.91.86.196:7687')
NEO4J_USER = os.environ.get('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'neo4j_lawintel_2027')

# LKIF Core legal concepts
LKIF_CORE_CONCEPTS = [
    # Norms and normative concepts
    ("norm", "LegalNorm", "A legal norm or rule"),
    ("obligation", "DeonticQualification", "A legal obligation"),
    ("permission", "DeonticQualification", "A legal permission"),
    ("prohibition", "DeonticQualification", "A legal prohibition"),
    ("liberty_right", "DeonticQualification", "A legal liberty right"),
    ("claim_right", "DeonticQualification", "A legal claim right"),
    ("power", "LegalPower", "A legal power"),
    ("immunity", "LegalImmunity", "A legal immunity"),
    ("liability", "LegalLiability", "A legal liability"),
    ("disability", "LegalDisability", "A legal disability"),

    # Legal roles
    ("legal_person", "LegalPerson", "A legal person"),
    ("natural_person", "NaturalPerson", "A natural person"),
    ("legal_agent", "LegalAgent", "A legal agent"),
    ("court", "Court", "A legal court"),
    ("judge", "Judge", "A legal judge"),
    ("lawyer", "Lawyer", "A legal lawyer"),
    ("prosecutor", "Prosecutor", "A legal prosecutor"),
    ("plaintiff", "Plaintiff", "A legal plaintiff"),
    ("defendant", "Defendant", "A legal defendant"),

    # Legal acts
    ("legal_act", "LegalAct", "A legal act"),
    ("legislative_act", "LegislativeAct", "A legislative act"),
    ("judicial_act", "JudicialAct", "A judicial act"),
    ("administrative_act", "AdministrativeAct", "An administrative act"),
    ("contract", "Contract", "A legal contract"),
    ("will", "Will", "A legal will"),
    ("treaty", "Treaty", "A legal treaty"),

    # Legal documents
    ("legal_document", "LegalDocument", "A legal document"),
    ("statute", "Statute", "A legal statute"),
    ("regulation", "Regulation", "A legal regulation"),
    ("case_law", "CaseLaw", "A legal case law"),
    ("constitution", "Constitution", "A legal constitution"),
]

# LegalRuleML concepts
LEGALRULEML_CONCEPTS = [
    ("obligation_rule", "ObligationRule", "An obligation rule"),
    ("permission_rule", "PermissionRule", "A permission rule"),
    ("prohibition_rule", "ProhibitionRule", "A prohibition rule"),
    ("defeasible_rule", "DefeasibleRule", "A defeasible rule"),
    ("strict_rule", "StrictRule", "A strict rule"),
    ("rule_priority", "RulePriority", "A rule priority"),
    ("rule_conflict", "RuleConflict", "A rule conflict"),
]

def create_ontology(driver):
    """Create legal ontology nodes and relationships in Neo4j."""
    with driver.session() as session:
        # Create ontology root node
        session.run("""
            MERGE (o:Ontology {name: 'LegalOntology'})
            SET o.description = 'Legal ontology extension layer on top of life ontology',
                o.base = 'LKIF Core 1.1 + LegalRuleML 1.0',
                o.loaded_at = datetime()
        """)

        # Create LKIF Core concepts
        print("Creating LKIF Core concepts...")
        for name, label, description in LKIF_CORE_CONCEPTS:
            session.run("""
                MERGE (c:LegalConcept {name: $name})
                SET c.label = $label,
                    c.description = $description,
                    c.source = 'LKIF Core 1.1',
                    c.category = 'legal_concept'
            """, name=name, label=label, description=description)

        # Create LegalRuleML concepts
        print("Creating LegalRuleML concepts...")
        for name, label, description in LEGALRULEML_CONCEPTS:
            session.run("""
                MERGE (c:LegalConcept {name: $name})
                SET c.label = $label,
                    c.description = $description,
                    c.source = 'LegalRuleML 1.0',
                    c.category = 'legal_rule'
            """, name=name, label=label, description=description)

        # Create relationships between concepts
        print("Creating ontology relationships...")
        relationships = [
            # Legal norm relationships
            ("obligation", "IS_A", "norm"),
            ("permission", "IS_A", "norm"),
            ("prohibition", "IS_A", "norm"),
            ("liberty_right", "IS_A", "norm"),
            ("claim_right", "IS_A", "norm"),

            # Legal power relationships
            ("power", "IS_A", "norm"),
            ("immunity", "IS_A", "norm"),
            ("liability", "IS_A", "norm"),
            ("disability", "IS_A", "norm"),

            # Legal agent relationships
            ("legal_person", "IS_A", "legal_agent"),
            ("natural_person", "IS_A", "legal_person"),
            ("court", "IS_A", "legal_person"),
            ("judge", "IS_A", "legal_person"),
            ("lawyer", "IS_A", "legal_person"),
            ("prosecutor", "IS_A", "legal_person"),
            ("plaintiff", "IS_A", "natural_person"),
            ("defendant", "IS_A", "natural_person"),

            # Legal act relationships
            ("legal_act", "IS_A", "norm"),
            ("legislative_act", "IS_A", "legal_act"),
            ("judicial_act", "IS_A", "legal_act"),
            ("administrative_act", "IS_A", "legal_act"),
            ("contract", "IS_A", "legal_act"),
            ("will", "IS_A", "legal_act"),
            ("treaty", "IS_A", "legal_act"),

            # Legal document relationships
            ("legal_document", "IS_A", "legal_act"),
            ("statute", "IS_A", "legal_document"),
            ("regulation", "IS_A", "legal_document"),
            ("case_law", "IS_A", "legal_document"),
            ("constitution", "IS_A", "legal_document"),

            # Legal rule relationships
            ("obligation_rule", "IS_A", "obligation"),
            ("permission_rule", "IS_A", "permission"),
            ("prohibition_rule", "IS_A", "prohibition"),
            ("defeasible_rule", "IS_A", "obligation_rule"),
            ("strict_rule", "IS_A", "obligation_rule"),
        ]

        for source_name, rel_type, target_name in relationships:
            session.run("""
                MATCH (s:LegalConcept {name: $source})
                MATCH (t:LegalConcept {name: $target})
                MERGE (s)-[r:RELATED {type: $rel_type}]->(t)
                SET r.predicate = $rel_type
            """, source=source_name, target=target_name, rel_type=rel_type)

        # Create indexes
        print("Creating indexes...")
        session.run("CREATE CONSTRAINT legal_concept_name IF NOT EXISTS FOR (c:LegalConcept) REQUIRE c.name IS UNIQUE")
        session.run("CREATE CONSTRAINT document_id IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE")
        session.run("CREATE CONSTRAINT domain_name IF NOT EXISTS FOR (d:Domain) REQUIRE d.name IS UNIQUE")
        session.run("CREATE CONSTRAINT case_type_name IF NOT EXISTS FOR (c:CaseType) REQUIRE c.name IS UNIQUE")
        session.run("CREATE CONSTRAINT actor_name IF NOT EXISTS FOR (a:Actor) REQUIRE a.name IS UNIQUE")
        session.run("CREATE CONSTRAINT institution_name IF NOT EXISTS FOR (i:Institution) REQUIRE i.name IS UNIQUE")
        session.run("CREATE CONSTRAINT interaction_name IF NOT EXISTS FOR (i:Interaction) REQUIRE i.name IS UNIQUE")
        session.run("CREATE CONSTRAINT mental_state_name IF NOT EXISTS FOR (m:MentalState) REQUIRE m.name IS UNIQUE")

        print("Ontology import complete!")

def verify_ontology(driver):
    """Verify the ontology was imported correctly."""
    with driver.session() as session:
        result = session.run("MATCH (c:LegalConcept) RETURN count(c) AS count")
        print(f"Legal concepts: {result.single()['count']}")

        result = session.run("MATCH ()-[r]->() RETURN count(r) AS count")
        print(f"Relationships: {result.single()['count']}")

        result = session.run("MATCH (c:LegalConcept) RETURN c.name, c.label, c.source ORDER BY c.source, c.name LIMIT 20")
        print("\nSample concepts:")
        for record in result:
            print(f"  {record['c.name']} ({record['c.label']}) - {record['c.source']}")

def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        # Test connection
        with driver.session() as session:
            result = session.run("RETURN 1 AS test")
            print(f"Neo4j connection test: {result.single()['test']}")

        create_ontology(driver)
        verify_ontology(driver)

        print("\nOntology import complete!")

    finally:
        driver.close()

if __name__ == '__main__':
    main()
