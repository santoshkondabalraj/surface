"""
Load Sterling framework chunks from JSONL and upsert to Pinecone.

This script reuses the ingestion pipeline from oms_training_docs:
- Reads chunks.jsonl (output from app.ingestion.run)
- Uses the same ChunkRecord structure
- Embeds with Gemini multimodal embeddings (same as oms_training_docs)
- Upserts to Pinecone namespace: sterling-framework-rag

Flow:
  1. Use oms_training_docs ingestion to create chunks.jsonl (OCR → clean → chunk → embed)
  2. Copy chunks.jsonl here
  3. Run this script to upsert to Pinecone
"""
import json
import os
import sys
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from frontend/.env
env_path = Path(__file__).parent.parent.parent / 'frontend' / '.env'
load_dotenv(dotenv_path=env_path)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_chunks_from_jsonl(chunks_file: Path) -> list[dict]:
    """Load chunks from JSONL file (output from oms_training_docs ingestion)."""
    if not chunks_file.exists():
        raise FileNotFoundError(f"Chunks file not found: {chunks_file}")

    chunks = []
    with open(chunks_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
                chunks.append(chunk)
            except json.JSONDecodeError as e:
                logger.warning(f"Line {line_num}: Failed to parse JSON: {e}")
                continue

    logger.info(f"Loaded {len(chunks)} chunks from {chunks_file}")
    return chunks


def upsert_to_pinecone(chunks: list[dict]) -> int:
    """
    Upsert chunks to Pinecone namespace: sterling-framework-rag.

    Args:
        chunks: List of chunk dicts from oms_training_docs (ChunkRecord.as_json())

    Returns:
        Number of successfully upserted chunks
    """
    try:
        from pinecone import Pinecone
    except ImportError:
        logger.error("pinecone-client not installed. Run: pip install pinecone-client")
        sys.exit(1)

    pinecone_api_key = os.getenv("PINECONE_API_KEY")
    # Use dedicated Sterling framework index (1536-dim), not the shared oms-skills-hybrid (3072-dim)
    pinecone_index_name = "sterling-framework"
    namespace = "default"  # Use default namespace in dedicated index

    if not pinecone_api_key:
        logger.error("PINECONE_API_KEY environment variable not set")
        sys.exit(1)

    # Connect to Pinecone
    try:
        pc = Pinecone(api_key=pinecone_api_key)
        index = pc.Index(pinecone_index_name)
        logger.info(f"Connected to Pinecone index: {pinecone_index_name}")
    except Exception as e:
        logger.error(f"Failed to connect to Pinecone: {e}")
        sys.exit(1)

    # Prepare vectors for upsert
    # ChunkRecord.as_json() format: {chunk_id, payload, embed_text, bm25_text, metadata}
    # Embeddings are stored in metadata.embedding (from our embed_chunks.py script)
    vectors_to_upsert = []
    skipped = 0

    for idx, chunk in enumerate(chunks):
        chunk_id = chunk.get("chunk_id")
        metadata = chunk.get("metadata", {})
        embedding = metadata.get("embedding")  # Extract from metadata

        if not chunk_id or not embedding:
            logger.warning(f"Chunk {idx}: Missing chunk_id or embedding; skipping")
            skipped += 1
            continue

        # Ensure embedding is a list of floats
        if isinstance(embedding, str):
            try:
                embedding = json.loads(embedding)
            except:
                logger.warning(f"Chunk {chunk_id}: embedding is not valid JSON; skipping")
                skipped += 1
                continue

        # Prepare metadata (Pinecone metadata can only store strings/numbers/bools, not vectors)
        clean_metadata = {}

        # Copy string/number/bool fields from original metadata
        for key, value in metadata.items():
            if key == "embedding":  # Skip embedding - it goes to vector parameter
                continue
            # Convert values to Pinecone-compatible types
            if isinstance(value, (str, int, float, bool)):
                clean_metadata[key] = value
            elif isinstance(value, list) and all(isinstance(x, str) for x in value):
                clean_metadata[key] = value
            elif value is None:
                pass  # Skip None values
            else:
                # Convert other types to string
                clean_metadata[key] = str(value)

        # Add content fields for consistency with retriever.py expectations
        clean_metadata["enriched_content"] = chunk.get("payload", "")[:10000]  # Limit size
        clean_metadata["content"] = chunk.get("payload", "")[:10000]
        clean_metadata["chunk_id"] = chunk_id

        # Ensure required fields for our retriever
        if "doc_name" not in clean_metadata:
            clean_metadata["doc_name"] = "Sterling Framework"
        if "lesson" not in clean_metadata:
            clean_metadata["lesson"] = ""
        if "section" not in clean_metadata:
            clean_metadata["section"] = ""
        if "page" not in clean_metadata:
            clean_metadata["page"] = ""
        if "content_type" not in clean_metadata:
            clean_metadata["content_type"] = metadata.get("embed_kind", "text")

        vectors_to_upsert.append((chunk_id, embedding, clean_metadata))

        if len(vectors_to_upsert) % 100 == 0:
            logger.info(f"Prepared {len(vectors_to_upsert)} vectors...")

    if skipped > 0:
        logger.warning(f"Skipped {skipped}/{len(chunks)} chunks due to missing data")

    logger.info(f"Total vectors to upsert: {len(vectors_to_upsert)}")

    # Upsert in batches
    batch_size = 100
    upserted_count = 0

    for batch_idx in range(0, len(vectors_to_upsert), batch_size):
        batch = vectors_to_upsert[batch_idx:batch_idx + batch_size]

        try:
            index.upsert(vectors=batch, namespace=namespace)
            upserted_count += len(batch)
            logger.info(f"Upserted batch {batch_idx // batch_size + 1}: {len(batch)} vectors")
        except Exception as e:
            logger.error(f"Failed to upsert batch {batch_idx // batch_size + 1}: {e}")
            continue

    logger.info(f"✅ Successfully upserted {upserted_count}/{len(vectors_to_upsert)} vectors")
    logger.info(f"📍 Namespace: {namespace}")

    # Verify upsert
    try:
        stats = index.describe_index_stats()
        ns_stats = stats.get("namespaces", {}).get(namespace, {})
        vector_count = ns_stats.get("vector_count", 0)
        logger.info(f"✓ Verified: {vector_count} vectors now in namespace {namespace}")
    except Exception as e:
        logger.warning(f"Could not verify upsert stats: {e}")

    return upserted_count


def main():
    """Main entry point."""
    # Determine chunks file path
    chunks_file = Path(__file__).parent.parent / "data/sterling_framework/chunks.jsonl"

    logger.info(f"Loading chunks from: {chunks_file}")

    # Load chunks
    try:
        chunks = load_chunks_from_jsonl(chunks_file)
    except FileNotFoundError as e:
        logger.error(f"Error: {e}")
        logger.info("To prepare chunks, run oms_training_docs ingestion pipeline:")
        logger.info("  cd final/backend")
        logger.info("  python -m app.ingestion.run  # processes PDFs -> chunks.jsonl")
        logger.info("Then copy chunks.jsonl to:")
        logger.info(f"  {chunks_file}")
        sys.exit(1)

    if not chunks:
        logger.error("No chunks found in file")
        sys.exit(1)

    # Upsert to Pinecone
    upserted = upsert_to_pinecone(chunks)

    if upserted == 0:
        logger.error("No chunks were upserted")
        sys.exit(1)

    logger.info("✅ Sterling framework chunks successfully loaded to Pinecone!")


if __name__ == "__main__":
    main()
