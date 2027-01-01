#!/usr/bin/env python3
"""
Import LKIF Core 1.1 and LegalRuleML 1.0 into Neo4j as legal extension layer.

This script downloads the ontology Turtle files and loads them into Neo4j
as the legal extension layer on top of the life ontology.
"""

import os
import sys
import io
import requests
from pathlib import Path
from neo4j import GraphDatabase

# Neo4j connection
NEO4J_URI = os.environ.get('NEO4J_URI', 'bolt://neo4j:7687')
NEO4J_USER = os.environ.get('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'neo4j_lawintel_2027')

# Ontology sources
LKIF_CORE_TTL_URL = 'https://raw.githubusercontent.com/liquid-legal-institute/Legal-Ontologies/master/legal/LKIF%20Core%201.1/LKIF-Core.ttl'
LEGALRULEML_TTL_URL = 'https://raw.githubusercontent.com/liquid-legal-institute/Legal-Ontologies/master/legal/LegalRuleML%201.0/LegalRuleML.ttl'

def download_ttl(url: str) -> str:
    """Download TTL file from URL."""
    print(f"Downloading {url}...")
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    return response.text

def load_ttl_into_neo4j(driver, ttl_content: str, ontology_name: str):
    """Load TTL content into Neo4j using APOC loadTTL or manual parsing."""
    with driver.session() as session:
        # First, create ontology node
        session.run("""
            MERGE (o:Ontology {name: $name})
            SET o.loaded_at = datetime(),
                o.format = 'ttl',
                o.source_url = $url
        """, name=ontology_name, url="")
        
        # Parse TTL and create nodes/relationships
        # Simple TTL parser: subject predicate object .
        lines = ttl_content.split('\n')
        triples = []
        current_triple = []
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            # Handle multi-line triples
            if line.endswith('.'):
                current_triple.append(line[:-1].strip())
                if current_triple:
                    triples.append(' '.join(current_triple))
                current_triple = []
            else:
                current_triple.append(line)
        
        print(f"Parsed {len(triples)} triples from {ontology_name}")
        
        # Insert triples as nodes and relationships
        count = 0
        for triple in triples:
            parts = triple.split(' ', 2)
            if len(parts) < 3:
                continue
            
            subject = parts[0].strip('<>')
            predicate = parts[1].strip('<>')
            obj = parts[2].strip('<>')
            
            # Create or merge subject node
            session.run("""
                MERGE (s:Entity {uri: $uri})
                SET s.label = $label
            """, uri=subject, label=subject.split('#')[-1].split('/')[-1])
            
            # Create or merge object node (if it's a URI, not a literal)
            if obj.startswith('<') or (obj.startswith('"') is False and ':' in obj):
                obj_uri = obj.strip('<>')
                session.run("""
                    MERGE (o:Entity {uri: $uri})
                    SET o.label = $label
                """, uri=obj_uri, label=obj_uri.split('#')[-1].split('/')[-1])
                
                # Create relationship
                pred_label = predicate.split('#')[-1].split('/')[-1].replace(' ', '_').replace('-', '_')
                session.run(f"""
                    MATCH (s:Entity {{uri: $s_uri}}), (o:Entity {{uri: $o_uri}})
                    MERGE (s)-[r:{pred_label}]->(o)
                    SET r.predicate = $pred
                """, s_uri=subject, o_uri=obj_uri, pred=predicate)
            count += 1
        
        print(f"Imported {count} triples from {ontology_name}")

def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    try:
        # Test connection
        with driver.session() as session:
            result = session.run("RETURN 1 AS test")
            print(f"Neo4j connection test: {result.single()['test']}")
        
        # Download and load LKIF Core
        lkif_ttl = download_ttl(LKIF_CORE_TTL_URL)
        print(f"Downloaded LKIF Core: {len(lkif_ttl)} chars")
        load_ttl_into_neo4j(driver, lkif_ttl, "LKIF Core 1.1")
        
        # Download and load LegalRuleML
        legalrdf_ttl = download_ttl(LEGALRULEML_TTL_URL)
        print(f"Downloaded LegalRuleML: {len(legalrdf_ttl)} chars")
        load_ttl_into_neo4j(driver, legalrdf_ttl, "LegalRuleML 1.0")
        
        print("Ontology import complete!")
        
    finally:
        driver.close()

if __name__ == '__main__':
    main()
