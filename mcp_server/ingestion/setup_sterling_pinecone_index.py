"""
Create a new Pinecone index for Sterling framework RAG (1536-dim).

This script creates a dedicated index for Sterling technical framework,
separate from the existing oms-skills-hybrid index (3072-dim).

Usage:
  python setup_sterling_pinecone_index.py
"""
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


def create_sterling_index():
    """Create Pinecone index for Sterling framework (1536-dim)."""
    try:
        from pinecone import Pinecone
    except ImportError:
        logger.error("pinecone-client not installed. Run: pip install pinecone-client")
        sys.exit(1)

    pinecone_api_key = os.getenv("PINECONE_API_KEY")
    if not pinecone_api_key:
        logger.error("PINECONE_API_KEY environment variable not set")
        sys.exit(1)

    # Index configuration
    INDEX_NAME = "sterling-framework"  # New dedicated index
    DIMENSION = 1536  # Gemini embedding-2 dimension
    METRIC = "cosine"

    pc = Pinecone(api_key=pinecone_api_key)

    # Check if index already exists
    try:
        existing_indexes = pc.list_indexes()
        if any(idx.name == INDEX_NAME for idx in existing_indexes.indexes):
            logger.info(f"Index '{INDEX_NAME}' already exists")
            return INDEX_NAME
    except Exception as e:
        logger.warning(f"Could not list indexes: {e}")

    # Create new index
    logger.info(f"Creating Pinecone index: {INDEX_NAME} ({DIMENSION}-dim, {METRIC})")
    try:
        pc.create_index(
            name=INDEX_NAME,
            dimension=DIMENSION,
            metric=METRIC,
            spec={
                "serverless": {
                    "cloud": "aws",
                    "region": "us-east-1"
                }
            }
        )
        logger.info(f"✓ Index '{INDEX_NAME}' created successfully")
        return INDEX_NAME
    except Exception as e:
        if "already exists" in str(e):
            logger.info(f"Index '{INDEX_NAME}' already exists")
            return INDEX_NAME
        logger.error(f"Failed to create index: {e}")
        sys.exit(1)


def verify_index(index_name: str):
    """Verify the index is ready and check dimensions."""
    try:
        from pinecone import Pinecone
    except ImportError:
        logger.error("pinecone-client not installed")
        sys.exit(1)

    pinecone_api_key = os.getenv("PINECONE_API_KEY")
    pc = Pinecone(api_key=pinecone_api_key)

    try:
        index = pc.Index(index_name)
        stats = index.describe_index_stats()
        logger.info(f"Index stats:")
        logger.info(f"  Total dimension: {stats.get('dimension', 'N/A')}")
        logger.info(f"  Total vectors: {stats.get('total_vector_count', 0)}")
        logger.info(f"  Namespaces: {list(stats.get('namespaces', {}).keys())}")
        return True
    except Exception as e:
        logger.error(f"Failed to verify index: {e}")
        return False


if __name__ == "__main__":
    logger.info("Setting up Sterling framework Pinecone index...")
    index_name = create_sterling_index()
    logger.info(f"Using index: {index_name}")

    if verify_index(index_name):
        logger.info("✓ Index is ready for Sterling framework chunks")
    else:
        logger.warning("Could not verify index, but it may still be initializing...")
