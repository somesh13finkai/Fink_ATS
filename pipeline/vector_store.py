"""
pipeline/vector_store.py — Convenience facade over VectorStore provider.

Import this module throughout the pipeline; swap provider in one place.
"""

from providers.vector_chroma import get_vector_store
from providers.base import VectorStore
from settings import get_settings
import numpy as np
from typing import List, Dict, Any

_settings = get_settings()


def _collection_name(job_id: str) -> str:
    """Derive ChromaDB collection name from job_id."""
    # ChromaDB collection names must be alphanumeric + _ + -
    safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in job_id)
    return f"{_settings.CHROMA_COLLECTION_PREFIX}_{safe}"


def upsert_document(
    doc_id: str,
    chunks: List[str],
    embeddings: List[np.ndarray],
    metadata: Dict[str, Any],
    job_id: str,
) -> None:
    """Upsert a document's chunks into the job-scoped collection."""
    store = get_vector_store()
    store.upsert(
        doc_id=doc_id,
        chunks=chunks,
        embeddings=embeddings,
        metadata=metadata,
        collection_name=_collection_name(job_id),
    )


def query_top_k(
    jd_vector: np.ndarray,
    job_id: str,
    k: int = None,
) -> List[Dict[str, Any]]:
    """Query the job-scoped collection for top-k most similar documents."""
    if k is None:
        k = _settings.TOP_K
    store = get_vector_store()
    return store.query(
        jd_vector=jd_vector,
        collection_name=_collection_name(job_id),
        n_results=k,
    )
