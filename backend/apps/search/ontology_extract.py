#!/usr/bin/env python3
"""
Ontology extraction pipeline for LawIntel.

Extracts ontological representations from documents using LLM,
stores them in Neo4j as a connected graph.

Pipeline:
1. Fetch documents from PostgreSQL (those without embeddings yet, or all)
2. For each document, call LLM to extract ontological representation
3. Store extracted data in Neo4j as connected graph nodes/relationships
4. Handle schema evolution (new life domain concepts)
5. Checkpoint progress for resumability

Environment variables:
- POSTGRES_*: Database connection
- NEO4J_*: Neo4j connection
- NVIDIA_API_KEY: NVIDIA API for LLM calls
- NVIDIA_API_BASE: NVIDIA API base URL (default: https://integrate.api.nvidia.com/v1)
"""

import os
import sys
import json
import time
import logging
from pathlib import Path
from typing import Optional

import numpy as np
import psycopg2
from neo4j import GraphDatabase
import openai

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/tmp/ontology_extract.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Neo4j connection
NEO4J_URI = os.environ.get('NEO4J_URI', 'bolt://144.91.86.196:7687')
NEO4J_USER = os.environ.get('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'neo4j_lawintel_2027')

# PostgreSQL connection
DB_HOST = os.environ.get('POSTGRES_HOST', '144.91.86.196')
DB_PORT = int(os.environ.get('POSTGRES_PORT', '5432'))
DB_NAME = os.environ.get('POSTGRES_DB', 'lawintel')
DB_USER = os.environ.get('POSTGRES_USER', 'lawintel')
DB_PASSWORD = os.environ.get('POSTGRES_PASSWORD')

# NVIDIA API for LLM
NVIDIA_API_KEY = os.environ.get('NVIDIA_API_KEY')
NVIDIA_API_BASE = os.environ.get('NVIDIA_API_BASE', 'https://integrate.api.nvidia.com/v1')
NVIDIA_MODEL = os.environ.get('NVIDIA_MODEL', 'meta/llama-3.1-8b-instruct')

# Extraction limits
BATCH_SIZE = 50
MAX_DOCS = None  # None = all documents
MAX_TAGS_PER_CATEGORY = {
    "actors": 5,
    "institutions": 5,
    "interactions": 8,
    "mental_states": 5,
    "domains": 3
}
MAX_TOTAL_TAGS = 20

# Checkpoint file
CHECKPOINT_FILE = Path('/tmp/ontology_extract_checkpoint.json')


def load_checkpoint() -> dict:
    """Load checkpoint for resumable processing."""
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE, 'r') as f:
            return json.load(f)
    return {"last_doc_id": None, "processed_count": 0}


def save_checkpoint(checkpoint: dict):
    """Save checkpoint for resumable processing."""
    with open(CHECKPOINT_FILE, 'w') as f:
        json.dump(checkpoint, f)


def get_db_connection():
    """Get PostgreSQL connection."""
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER,
        password=DB_PASSWORD, connect_timeout=10
    )


def get_neo4j_driver():
    """Get Neo4j driver."""
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def get_llm_client():
    """Get OpenAI client configured for NVIDIA API."""
    return openai.OpenAI(
        api_key=NVIDIA_API_KEY,
        base_url=NVIDIA_API_BASE
    )


def load_ontology_schema() -> dict:
    """Load the current ontology schema from file."""
    schema_path = Path(__file__).parent.parent / '..' / '..' / '..' / 'docs' / 'ontology_search' / 'ontology_schema.md'
    # For now, return a minimal schema - will be enhanced to read from file
    return {
        "primitives": ["case_type", "institutions", "actors", "interactions", "mental_states", "domains"],
        "max_tags_per_category": MAX_TAGS_PER_CATEGORY,
        "max_total_tags": MAX_TOTAL_TAGS,
        "case_types": ["criminal_insult", "contract_dispute", "medical_negligence", "dismissal_case", "annulment_lawsuit"],
        "actors": ["plaintiff", "defendant", "lawyer", "doctor", "patient", "judge", "prosecutor"],
        "institutions": ["court", "hospital", "bank", "prosecutor_office", "police"],
        "interactions": ["insult", "file_lawsuit", "treat", "diagnose", "breach_of_contract", "non_payment"],
        "mental_states": ["anger", "hatred", "direct_intent", "negligence", "trust", "fear"],
        "domains": ["healthcare", "finance", "private_life", "employment", "property", "commerce", "technology", "environment", "education", "government", "military"]
    }


def extract_ontology_from_text(text: str, schema: dict, client: openai.OpenAI) -> dict:
    """
    Extract ontological representation from document text using LLM.

    Returns a dict with:
    - life_domain: list of domain names
    - case_type: case type name
    - actors: list of actor names
    - institutions: list of institution names
    - interactions: list of interaction names
    - mental_states: list of mental state names
    """
    schema_str = json.dumps(schema, indent=2)

    prompt = f"""You are a legal ontology extraction expert. Your task is to analyze a legal document and extract its ontological representation.

CURRENT ONTOLOGY SCHEMA:
{json.dumps(schema, indent=2)}

INSTRUCTIONS:
1. Analyze the document text and identify:
   - life_domain: The life domain(s) the case is about (healthcare, finance, private_life, employment, property, commerce, technology, environment, education, government, military)
   - case_type: The type of legal case
   - actors: Who is involved (plaintiff, defendant, lawyer, doctor, patient, etc.)
   - institutions: What institutions are involved (court, hospital, bank, prosecutor_office, etc.)
   - interactions: What actions occurred (insult, file_lawsuit, treat, diagnose, lend, breach_of_contract, non_payment, etc.)
   - mental_states: Mental/emotional states (anger, hatred, direct_intent, negligence, trust, fear, etc.)

2. TAG LIMITS: Maximum {MAX_TAGS_PER_CATEGORY.get('actors', 5)} actors, {MAX_TAGS_PER_CATEGORY.get('institutions', 5)} institutions, {MAX_TAGS_PER_CATEGORY.get('interactions', 8)} interactions, {MAX_TAGS_PER_CATEGORY.get('mental_states', 5)} mental_states, {MAX_TAGS_PER_CATEGORY.get('domains', 3)} domains. Total max {MAX_TOTAL_TAGS} tags.

3. If a concept doesn't exist in the schema, use the closest matching existing concept. Do NOT invent new concepts.

4. Output ONLY valid JSON, no markdown formatting, no explanations.

DOCUMENT TEXT:
{text[:4000]}  # First 4000 chars for efficiency

OUTPUT FORMAT:
{{
  "life_domain": ["domain1", "domain2"],
  "case_type": "case_type_name",
  "actors": ["actor1", "actor2"],
  "institutions": ["inst1", "inst2"],
  "interactions": ["interaction1", "interaction2"],
  "mental_states": ["mental_state1", "mental_state2"]
}}
"""

    try:
        response = client.chat.completions.create(
            model=NVIDIA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=500,
            top_p=0.9
        )
        content = response.choices[0].message.content.strip()

        # Try to parse JSON
        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
            else:
                raise ValueError(f"Could not parse JSON from: {content[:200]}")

        # Validate and limit tags
        result = validate_and_limit_tags(result, schema)

        return result

    except Exception as e:
        logger.error(f"LLM extraction failed: {e}")
        return {
            "life_domain": [],
            "case_type": "unknown",
            "actors": [],
            "institutions": [],
            "interactions": [],
            "mental_states": []
        }


def validate_and_limit_tags(result: dict, schema: dict) -> dict:
    """Validate and limit tags according to schema."""
    max_tags = MAX_TAGS_PER_CATEGORY
    max_total = MAX_TOTAL_TAGS

    for key in ["actors", "institutions", "interactions", "mental_states", "domains"]:
        if key in result and isinstance(result[key], list):
            limit = max_tags.get(key, 5)
            result[key] = result[key][:limit]

    # Enforce total tag limit
    total = sum(len(result.get(k, [])) for k in ["actors", "institutions", "interactions", "mental_states", "domains"])
    if total > max_total:
        # Proportionally reduce
        scale = max_total / total
        for key in ["actors", "institutions", "interactions", "mental_states", "domains"]:
            if key in result and isinstance(result[key], list):
                new_len = max(1, int(len(result[key]) * scale))
                result[key] = result[key][:new_len]

    return result


def store_embedding_in_neo4j(driver, doc_id: str, embedding: dict):
    """Store ontological embedding in Neo4j as a connected graph."""
    with driver.session() as session:
        # Create Document node
        session.run("""
            MERGE (d:Document {id: $doc_id})
            SET d.embedding_loaded = true,
                d.embedding_loaded_at = datetime()
        """, doc_id=doc_id)

        # Domain
        for domain_name in embedding.get("life_domain", []):
            session.run("""
                MERGE (dom:Domain {name: $name})
                SET dom.type = 'life_domain'
            """, name=domain_name)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (dom:Domain {name: $name})
                MERGE (d)-[:HAS_DOMAIN]->(dom)
            """, doc_id=doc_id, name=domain_name)

        # Case type
        case_type = embedding.get("case_type")
        if case_type:
            session.run("""
                MERGE (ct:CaseType {name: $name})
                SET ct.family = 'unknown'
            """, name=case_type)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (ct:CaseType {name: $name})
                MERGE (d)-[:HAS_CASE_TYPE]->(ct)
            """, doc_id=doc_id, name=case_type)

        # Actors
        for actor_name in embedding.get("actors", []):
            session.run("""
                MERGE (a:Actor {name: $name})
                SET a.type = 'natural_person'
            """, name=actor_name)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (a:Actor {name: $name})
                MERGE (d)-[:HAS_ACTOR]->(a)
            """, doc_id=doc_id, name=actor_name)

        # Institutions
        for inst_name in embedding.get("institutions", []):
            session.run("""
                MERGE (i:Institution {name: $name})
                SET i.type = 'organization'
            """, name=inst_name)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (i:Institution {name: $name})
                MERGE (d)-[:HAS_INSTITUTION]->(i)
            """, doc_id=doc_id, name=inst_name)

        # Interactions
        for int_name in embedding.get("interactions", []):
            session.run("""
                MERGE (i:Interaction {name: $name})
                SET i.type = 'substantive_act'
            """, name=int_name)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (i:Interaction {name: $name})
                MERGE (d)-[:HAS_INTERACTION]->(i)
            """, doc_id=doc_id, name=int_name)

        # Mental states
        for ms_name in embedding.get("mental_states", []):
            session.run("""
                MERGE (ms:MentalState {name: $name})
                SET ms.type = 'emotion'
            """, name=ms_name)
            session.run("""
                MATCH (d:Document {id: $doc_id}), (ms:MentalState {name: $name})
                MERGE (d)-[:HAS_MENTAL_STATE]->(ms)
            """, doc_id=doc_id, name=ms_name)


def extract_and_store(doc_id: str, full_text: str, client: openai.OpenAI, driver, schema: dict) -> bool:
    """Extract ontology from a document and store in Neo4j."""
    try:
        embedding = extract_ontology_from_text(full_text, schema, client)
        store_embedding_in_neo4j(driver, doc_id, embedding)
        logger.info(f"Extracted embedding for document {doc_id}: domain={embedding.get('life_domain')}, type={embedding.get('case_type')}")
        return True
    except Exception as e:
        logger.error(f"Failed to extract embedding for document {doc_id}: {e}")
        return False


def main():
    """Main extraction pipeline."""
    if not NVIDIA_API_KEY:
        logger.error("NVIDIA_API_KEY not set. Please set it in .env file.")
        sys.exit(1)

    # Load schema
    schema = load_ontology_schema()
    logger.info(f"Loaded ontology schema with {len(schema.get('domains', []))} domains")

    # Initialize clients
    client = get_llm_client()
    driver = get_neo4j_driver()

    # Load checkpoint
    checkpoint = load_checkpoint()
    last_doc_id = checkpoint.get("last_doc_id")
    processed_count = checkpoint.get("processed_count", 0)

    # Get documents from PostgreSQL
    conn = get_db_connection()
    cur = conn.cursor()

    # Get documents without embeddings yet (or all if no checkpoint)
    if last_doc_id:
        cur.execute("""
            SELECT d.id, d.full_text
            FROM documents_document d
            WHERE d.full_text IS NOT NULL AND length(d.full_text) > 0
            AND d.id > %s
            ORDER BY d.id
            LIMIT %s
        """, (last_doc_id, BATCH_SIZE))
    else:
        cur.execute("""
            SELECT d.id, d.full_text
            FROM documents_document d
            WHERE d.full_text IS NOT NULL AND length(d.full_text) > 0
            ORDER BY d.id
            LIMIT %s
        """, (BATCH_SIZE,))

    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        logger.info("No documents to process. Extraction complete.")
        driver.close()
        return

    logger.info(f"Processing {len(rows)} documents (starting after {last_doc_id})")

    success_count = 0
    fail_count = 0

    for doc_id, full_text in rows:
        success = extract_and_store(doc_id, full_text, client, driver, schema)
        if success:
            success_count += 1
        else:
            fail_count += 1

        # Update checkpoint after each document
        checkpoint = {
            "last_doc_id": doc_id,
            "processed_count": processed_count + success_count + fail_count
        }
        save_checkpoint(checkpoint)

    logger.info(f"Batch complete: {success_count} succeeded, {fail_count} failed")
    logger.info(f"Checkpoint saved at doc_id={last_doc_id}")

    driver.close()


if __name__ == '__main__':
    main()
