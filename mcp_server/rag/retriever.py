"""
Hybrid retrieval + cross-encoder rerank adapted for Pinecone.

Query flow:
  query -> Gemini embedding (1536-dim, cached)
        -> Pinecone dense search (cosine similarity)
        -> BM25 sparse search (exact tokens)
        -> Reciprocal Rank Fusion (RRF)
        -> Cross-encoder reranking
        -> Top-N results to LLM
"""
import json
import os
import logging
from functools import lru_cache
from typing import Optional
from pathlib import Path

import numpy as np
from pinecone import Pinecone

logger = logging.getLogger(__name__)

# Configuration from environment
# Use dedicated Sterling framework index (1536-dim Gemini embeddings)
PINECONE_INDEX_NAME = "sterling-framework"
PINECONE_NAMESPACE = "default"  # Default namespace in dedicated index
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")

# Retrieval parameters
RETRIEVE_TOP_K = int(os.getenv("RETRIEVE_TOP_K", "10"))
RETRIEVE_K_EACH = int(os.getenv("RETRIEVE_K_EACH", "16"))
RERANK_TOP_N = int(os.getenv("RERANK_TOP_N", "5"))
DENSE_WEIGHT = float(os.getenv("DENSE_WEIGHT", "0.5"))
SPARSE_WEIGHT = float(os.getenv("SPARSE_WEIGHT", "0.5"))
FRAMEWORK_MIN_SCORE = float(os.getenv("FRAMEWORK_MIN_SCORE", "-6.0"))


@lru_cache(maxsize=1)
def _pinecone_index():
    """Get Pinecone index connection."""
    if not PINECONE_API_KEY:
        raise RuntimeError("PINECONE_API_KEY not set in environment")
    pc = Pinecone(api_key=PINECONE_API_KEY)
    return pc.Index(PINECONE_INDEX_NAME)


@lru_cache(maxsize=256)
def _query_embedding(query: str) -> list[float]:
    """Embed query using Gemini embedding-2 (same as chunks were embedded with google.genai)."""
    if not GEMINI_API_KEY:
        raise RuntimeError("GOOGLE_API_KEY not set in environment")

    try:
        # Use NEW google.genai Client API (same as oms_training_docs ingestion pipeline)
        import google.genai as genai
        from google.genai import types

        client = genai.Client(api_key=GEMINI_API_KEY)

        # Build query content with task prefix (matching ingestion pipeline)
        query_prefix = "task: question answering | query: "
        query_content = types.Content(
            parts=[types.Part.from_text(text=query_prefix + query)]
        )

        # Embed using same model as chunks: gemini-embedding-2 (1536-dim)
        result = client.models.embed_content(
            model="gemini-embedding-2",
            contents=[query_content],
            config={"output_dimensionality": 1536}
        )

        # Extract embedding vector from response
        embedding = list(result.embeddings[0].values)

        # L2 normalize (same as ingestion pipeline for <3072 dims)
        norm = np.sqrt(sum(x*x for x in embedding)) or 1.0
        # Convert to pure Python float to avoid numpy.float64 JSON serialization error
        return [float(x / norm) for x in embedding]
    except Exception as e:
        logger.error(f"Failed to embed query: {e}")
        raise


@lru_cache(maxsize=1)
def _bm25_index():
    """Load BM25 sparse index from chunks.jsonl."""
    try:
        from rank_bm25 import BM25Okapi
    except ImportError:
        logger.warning("rank_bm25 not installed; sparse search will be unavailable")
        return None

    chunks_file = Path(__file__).parent.parent / "data/sterling_framework/chunks.jsonl"
    if not chunks_file.exists():
        logger.warning(f"chunks.jsonl not found at {chunks_file}")
        return None

    # Load chunks and tokenize for BM25
    corpus = []
    with open(chunks_file, 'r', encoding='utf-8') as f:
        for line in f:
            chunk = json.loads(line)
            # BM25 needs text to tokenize (prefer bm25_text from ingestion, fallback to payload)
            text = chunk.get("bm25_text", chunk.get("payload", chunk.get("content", "")))
            tokens = text.split()
            if tokens:  # Only add non-empty token lists
                corpus.append(tokens)

    if not corpus:
        logger.warning("No chunks loaded for BM25")
        return None

    return BM25Okapi(corpus)


def retrieve(query: str, top_k: int = RETRIEVE_TOP_K) -> list[dict]:
    """
    Hybrid retrieve from Pinecone + BM25.

    Args:
        query: Question to retrieve documents for
        top_k: Number of top results to return

    Returns:
        List of retrieved chunks with metadata
    """
    index = _pinecone_index()

    # 1. Dense search via Pinecone
    query_vec = _query_embedding(query)
    dense_results = index.query(
        vector=query_vec,
        top_k=RETRIEVE_K_EACH,
        namespace=PINECONE_NAMESPACE,
        include_metadata=True
    )

    dense_docs = []
    for match in dense_results.get("matches", []):
        dense_docs.append({
            "chunk_id": match["id"],
            "content": match["metadata"].get("content", ""),
            "metadata": match["metadata"],
            "dense_score": match["score"]
        })

    # 2. Sparse search via BM25
    sparse_docs = []
    bm25 = _bm25_index()
    if bm25:
        query_tokens = query.split()
        scores = bm25.get_scores(query_tokens)

        # Get chunks again to associate with BM25 scores
        # Skip empty chunks to match BM25 corpus
        chunks_file = Path(__file__).parent.parent / "data/sterling_framework/chunks.jsonl"
        score_idx = 0
        with open(chunks_file, 'r', encoding='utf-8') as f:
            for line in f:
                chunk = json.loads(line)
                text = chunk.get("bm25_text", chunk.get("payload", chunk.get("content", "")))
                tokens = text.split()
                if tokens:  # Match BM25 filtering
                    if score_idx < len(scores) and scores[score_idx] > 0:
                        sparse_docs.append({
                            "chunk_id": chunk.get("chunk_id", f"chunk_{score_idx}"),
                            "content": chunk.get("payload", chunk.get("content", "")),
                            "metadata": chunk.get("metadata", {}),
                            "sparse_score": scores[score_idx]
                        })
                    score_idx += 1

    # 3. Fuse results (Reciprocal Rank Fusion)
    fused = _reciprocal_rank_fusion(dense_docs, sparse_docs)

    # 4. Rerank using cross-encoder if available
    final_results = rerank(query, fused[:RERANK_TOP_N])

    return final_results[:top_k]


def _reciprocal_rank_fusion(dense_docs: list[dict], sparse_docs: list[dict]) -> list[dict]:
    """Fuse dense and sparse results using Reciprocal Rank Fusion."""
    RRF_K = 60
    scores = {}
    docs_by_id = {}

    # Dense contribution
    for rank, doc in enumerate(dense_docs[:RETRIEVE_K_EACH]):
        chunk_id = doc["chunk_id"]
        scores[chunk_id] = scores.get(chunk_id, 0) + DENSE_WEIGHT / (RRF_K + rank)
        docs_by_id[chunk_id] = doc

    # Sparse contribution
    for rank, doc in enumerate(sparse_docs[:RETRIEVE_K_EACH]):
        chunk_id = doc["chunk_id"]
        scores[chunk_id] = scores.get(chunk_id, 0) + SPARSE_WEIGHT / (RRF_K + rank)
        if chunk_id not in docs_by_id:
            docs_by_id[chunk_id] = doc

    # Sort by fused score
    sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    return [docs_by_id[chunk_id] for chunk_id in sorted_ids]


def rerank(query: str, candidates: list[dict]) -> list[dict]:
    """
    Rerank candidates using cross-encoder.

    Args:
        query: Original query
        candidates: Candidate documents to rerank

    Returns:
        Reranked documents
    """
    if not candidates:
        return []

    try:
        from sentence_transformers import CrossEncoder
        model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=320)

        # Score each candidate
        pairs = [(query, doc["content"]) for doc in candidates]
        scores = model.predict(pairs, batch_size=32, show_progress_bar=False)

        # Attach scores and sort
        for doc, score in zip(candidates, scores):
            doc["rerank_score"] = float(score)

        return sorted(candidates, key=lambda x: x["rerank_score"], reverse=True)

    except ImportError:
        logger.warning("sentence-transformers not installed; returning fusion order")
        return candidates
    except Exception as e:
        logger.error(f"Reranking failed: {e}; returning fusion order")
        return candidates


def verify_index() -> dict:
    """Verify that the Pinecone index is properly configured."""
    status = {
        "pinecone_connected": False,
        "chunks_loaded": False,
        "bm25_ready": False,
        "total_vectors": 0,
        "namespace": PINECONE_NAMESPACE
    }

    try:
        index = _pinecone_index()
        stats = index.describe_index_stats()
        namespace_stats = stats.get("namespaces", {}).get(PINECONE_NAMESPACE, {})
        status["total_vectors"] = namespace_stats.get("vector_count", 0)
        status["pinecone_connected"] = True
    except Exception as e:
        status["error"] = f"Pinecone connection failed: {e}"
        return status

    # Check chunks file
    chunks_file = Path(__file__).parent.parent / "data/sterling_framework/chunks.jsonl"
    if chunks_file.exists():
        try:
            with open(chunks_file, 'r', encoding='utf-8') as f:
                count = sum(1 for _ in f)
            status["chunks_loaded"] = count > 0
        except Exception as e:
            status["error"] = f"Failed to read chunks: {e}"

    # Check BM25
    try:
        bm25 = _bm25_index()
        status["bm25_ready"] = bm25 is not None
    except Exception as e:
        status["bm25_error"] = str(e)

    return status
