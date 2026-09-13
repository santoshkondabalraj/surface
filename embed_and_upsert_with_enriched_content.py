#!/usr/bin/env python3
"""
Embed and upsert hierarchical enriched vectors to Pinecone WITH enriched_content in metadata.

Reads: inventory_api_vectors_hierarchical_enriched_final.json (358 vectors)
Embeds with Gemini model (3072 dimensions)
Upserts to: oms-skills-hybrid / tastemaker-bot namespace
INCLUDES enriched_content in metadata for full retrieval
"""

import json
import os
import time
from pathlib import Path
from pinecone import Pinecone
import google.generativeai as genai

# Load .env
env_file = Path("frontend/.env")
for line in open(env_file):
    line = line.strip()
    if line and "=" in line and not line.startswith("#"):
        key, value = line.split("=", 1)
        os.environ[key] = value

# Initialize clients
google_api_key = os.getenv('GOOGLE_API_KEY')
pinecone_api_key = os.getenv('PINECONE_API_KEY')

if not google_api_key or not pinecone_api_key:
    print("[ERROR] Missing API keys")
    exit(1)

genai.configure(api_key=google_api_key)
pc = Pinecone(api_key=pinecone_api_key)
index = pc.Index("oms-skills-hybrid")

print("\n" + "="*130)
print("EMBED AND UPSERT VECTORS WITH ENRICHED_CONTENT")
print("="*130)

# Load vectors to embed
vectors_file = Path("inventory_api_vectors_hierarchical_enriched_final.json")
with open(vectors_file, 'r', encoding='utf-8') as f:
    vectors_data = json.load(f)

vectors = vectors_data['vectors']
print(f"\n[*] Loaded {len(vectors)} vectors from {vectors_file}")

# Upsert configuration
batch_size = 10
namespace = "tastemaker-bot"
upserted_count = 0
errors = []

# Process vectors in batches
for batch_idx in range(0, len(vectors), batch_size):
    batch = vectors[batch_idx:batch_idx+batch_size]
    upsert_vectors = []

    print(f"\n[BATCH {batch_idx//batch_size + 1}] Processing vectors {batch_idx+1}-{min(batch_idx+batch_size, len(vectors))} of {len(vectors)}")

    for vec in batch:
        vector_id = vec['id']
        api_name = vec['api_name']
        aspect = vec.get('aspect', '')
        enriched_content = vec['enriched_content']

        try:
            # Embed with Gemini
            print(f"  [+] Embedding {api_name}/{aspect if aspect else 'parent'}...", end='', flush=True)

            embedding_result = genai.embed_content(
                model="models/gemini-embedding-001",
                content=enriched_content,
                task_type="retrieval_document"
            )

            embedding = embedding_result.get('embedding', []) if isinstance(embedding_result, dict) else (
                embedding_result.embedding if hasattr(embedding_result, 'embedding') else []
            )

            if not embedding or len(embedding) == 0:
                raise Exception("Empty embedding returned")

            # Build metadata - INCLUDING enriched_content
            # Pinecone allows up to 40KB per metadata value
            metadata = {
                'api_name': vec['api_name'],
                'is_parent': str(vec['is_parent']),
                'aspect': vec.get('aspect') or '',
                'parent_id': vec.get('parent_id') or '',
                'canonical_description': (vec.get('canonical_description') or '')[:500],
                'impact_keywords': ' '.join(vec.get('impact_keywords') or []),
                'user_exits': ' '.join(vec.get('user_exits') or []),
                'workstream': vec.get('workstream') or 'Inventory Management',
                'confidence': str(vec.get('confidence') or 0.95),
                'source': vec.get('source') or 'phase_1b_enriched_with_ues',
                'layer': vec.get('layer') or 'stable',
                'retrieval_task': vec.get('retrieval_task') or 'API_DOCUMENTATION',
                'aspects_available': ' '.join(vec.get('aspects_available') or []),
                'aspect_count': str(vec.get('aspect_count') or 0),
                # NEW: Include enriched_content as JSON string
                'enriched_content': json.dumps(enriched_content) if isinstance(enriched_content, dict) else str(enriched_content)
            }

            # Create vector for upsert
            upsert_vectors.append((vector_id, embedding, metadata))
            print(" [OK]")

        except Exception as e:
            error_msg = f"{api_name}/{aspect}: {str(e)}"
            print(f" [ERROR] {error_msg}")
            errors.append(error_msg)

    # Upsert batch to Pinecone
    if upsert_vectors:
        print(f"\n  [*] Upserting {len(upsert_vectors)} vectors to Pinecone...", end='', flush=True)
        try:
            index.upsert(vectors=upsert_vectors, namespace=namespace)
            upserted_count += len(upsert_vectors)
            print(f" [OK]")
            time.sleep(1)  # Rate limiting
        except Exception as e:
            print(f" [ERROR] Upsert failed: {e}")
            errors.append(f"Batch upsert failed: {e}")

print("\n" + "="*130)
print("EMBEDDING AND UPSERT COMPLETE")
print("="*130)

print(f"\nStatistics:")
print(f"  Total vectors processed: {len(vectors)}")
print(f"  Successfully upserted: {upserted_count}")
print(f"  Success rate: {(upserted_count/len(vectors)*100):.1f}%")
print(f"  Namespace: {namespace}")
print(f"  Index: oms-skills-hybrid")
print(f"  Enriched content: INCLUDED in metadata")

if errors:
    print(f"\n[WARNING] {len(errors)} errors occurred:")
    for error in errors[:10]:
        print(f"  - {error}")
    if len(errors) > 10:
        print(f"  ... and {len(errors) - 10} more")

print("\n" + "="*130)
print("NEXT STEPS: Update pinecone_skills.py to read enriched_content from metadata")
print("="*130)