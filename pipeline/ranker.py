"""
pipeline/ranker.py — Phase 3: Semantic search (ZERO LLM tokens).

Embeds the JD using the same local embedding model as resumes,
then queries ChromaDB for top-k cosine-similar candidates.
"""

import logging
import numpy as np
from typing import List, Dict, Any

from pipeline.embedder import embed_single
from pipeline.vector_store import query_top_k
from settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()


def embed_jd(jd_text: str) -> np.ndarray:
    """
    Embed the full job description text using the local embedding model.

    CRITICAL: Must use the SAME model that embedded the resumes for
    cosine distance to be meaningful.

    Args:
        jd_text: Full job description text string.

    Returns:
        Embedding vector as numpy array.
    """
    if not jd_text or not jd_text.strip():
        raise ValueError("Job description text cannot be empty.")
    return embed_single(jd_text)


def get_top_k(
    jd_vector: np.ndarray,
    job_id: str,
    k: int = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve top-k candidates from ChromaDB for a given job.

    Args:
        jd_vector: Embedded JD vector.
        job_id:    Scopes the search to this job's collection.
        k:         Number of candidates to return (default: settings.TOP_K).

    Returns:
        Sorted list of {doc_id, similarity_score, metadata, text} dicts,
        highest score first.
    """
    if k is None:
        k = _settings.TOP_K

    logger.info("Running semantic search for job_id=%s, top_k=%d", job_id, k)
    results = query_top_k(jd_vector=jd_vector, job_id=job_id, k=k)

    # Rename 'score' → 'similarity_score' for cleaner downstream API
    for r in results:
        r["similarity_score"] = r.pop("score", 0.0)

    # Sort descending by similarity
    results.sort(key=lambda x: x["similarity_score"], reverse=True)
    logger.info("Ranked %d candidates for job_id=%s", len(results), job_id)
    return results[:k]


def rank_candidates(jd_text: str, job_id: str, k: int = None) -> List[Dict[str, Any]]:
    """
    Full Phase 3 pipeline: embed JD → semantic search → return top-k.

    Args:
        jd_text: Raw job description text.
        job_id:  Job identifier.
        k:       Number of candidates (optional).

    Returns:
        Ranked list of candidate dicts.
    """
    jd_vector = embed_jd(jd_text)
    return get_top_k(jd_vector, job_id, k)
