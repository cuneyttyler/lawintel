#!/usr/bin/env python3
"""
Test ontology extraction for a single document without persisting to database.
Shows extracted ontology and evolution suggestions.
"""

import os
import sys
import json
import argparse

import openai

# NVIDIA API for LLM
NVIDIA_API_KEY = os.environ.get('NVIDIA_API_KEY')
NVIDIA_API_BASE = os.environ.get('NVIDIA_API_BASE', 'https://integrate.api.nvidia.com/v1')
NVIDIA_MODEL = os.environ.get('NVIDIA_MODEL', 'meta/llama-3.1-8b-instruct')

# Extraction limits
MAX_TAGS_PER_CATEGORY = {
    "actors": 5,
    "institutions": 5,
    "interactions": 8,
    "mental_states": 5,
    "domains": 3
}
MAX_TOTAL_TAGS = 20


def load_ontology_schema() -> dict:
    """Load the current ontology schema."""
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

3. For each concept, provide BOTH a name AND a URI:
   - name: Human-readable name (e.g., "John Doe", "insult", "healthcare")
   - uri: Wikidata Q-ID (e.g., "Q5" for human, "Q121364" for anger) or DBpedia URI if Wikidata ID is not known
   - If no URI is known, use the name as the URI

4. Output ONLY valid JSON, no markdown formatting, no explanations.

DOCUMENT TEXT:
{text[:4000]}

OUTPUT FORMAT:
{{
  "life_domain": [{{"name": "healthcare", "uri": "wikidata:Q14482080"}}],
  "case_type": {{"name": "criminal_insult", "uri": "wikidata:Q..."}},
  "actors": [{{"name": "john_doe", "uri": "wikidata:Q5"}}],
  "institutions": [{{"name": "sulh_ceza_mahkemesi", "uri": "wikidata:Q..."}}],
  "interactions": [{{"name": "insult", "uri": "wikidata:Q..."}}],
  "mental_states": [{{"name": "anger", "uri": "wikidata:Q121364"}}]
}}
"""

    try:
        response = client.chat.completions.create(
            model=NVIDIA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=800,
            top_p=0.9
        )
        content = response.choices[0].message.content.strip()

        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
            else:
                raise ValueError(f"Could not parse JSON from: {content[:200]}")

        return validate_and_limit_tags(result, schema)

    except Exception as e:
        logger.error(f"LLM extraction failed: {e}")
        return {
            "life_domain": [],
            "case_type": {"name": "unknown", "uri": "unknown"},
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

    total = sum(len(result.get(k, [])) for k in ["actors", "institutions", "interactions", "mental_states", "domains"])
    if total > max_total:
        scale = max_total / total
        for key in ["actors", "institutions", "interactions", "mental_states", "domains"]:
            if key in result and isinstance(result[key], list):
                new_len = max(1, int(len(result[key]) * scale))
                result[key] = result[key][:new_len]

    return result


import logging
import logging
import sys

logger = logging.getLogger(__name__)


def main():
    if not NVIDIA_API_KEY:
        logger.error("NVIDIA_API_KEY not set. Please set it in environment.")
        sys.exit(1)

    client = openai.OpenAI(
        api_key=NVIDIA_API_KEY,
        base_url=NVIDIA_API_BASE
    )

    schema = load_ontology_schema()

    # Read document from file or stdin
    if len(sys.argv) > 1:
        doc_path = sys.argv[1]
        with open(doc_path, 'r', encoding='utf-8') as f:
            text = f.read()
    else:
        text = sys.stdin.read()

    print(f"Document length: {len(text)} chars")
    print(f"First 200 chars: {text[:200]}")
    print()

    embedding = extract_ontology_from_text(text, schema, client)

    print("\n=== EXTRACTED ONTOLOGY ===")
    print(json.dumps(embedding, indent=2, ensure_ascii=False))

    print("\n=== EXTRACTION SUMMARY ===")
    print(f"Life domains: {[d.get('name', d) if isinstance(d, dict) else d for d in embedding.get('life_domain', [])]}")
    print(f"Case type: {embedding.get('case_type', {}).get('name', embedding.get('case_type')) if isinstance(embedding.get('case_type'), dict) else embedding.get('case_type')}")
    print(f"Actors: {[a.get('name', a) if isinstance(a, dict) else a for a in embedding.get('actors', [])]}")
    print(f"Institutions: {[i.get('name', i) if isinstance(i, dict) else i for i in embedding.get('institutions', [])]}")
    print(f"Interactions: {[i.get('name', i) if isinstance(i, dict) else i for i in embedding.get('interactions', [])]}")
    print(f"Mental states: {[m.get('name', m) if isinstance(m, dict) else m for m in embedding.get('mental_states', [])]}")

    # Show URI usage
    print("\n=== URI USAGE ===")
    for cat in ["life_domain", "actors", "institutions", "interactions", "mental_states"]:
        items = embedding.get(cat, [])
        uri_count = sum(1 for item in items if isinstance(item, dict) and item.get("uri", "").startswith(("wikidata:", "http://", "https://")))
        print(f"  {cat}: {len(items)} items, {uri_count} with URIs")


if __name__ == '__main__':
    main()
