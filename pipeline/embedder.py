"""
pipeline/embedder.py — Thin wrapper for embedding provider.

Exposes encode() and embed_single() using the singleton LocalEmbeddingProvider.
"""

import numpy as np
from typing import List
from providers.embedding_local import get_embedding_provider


def encode(texts: List[str]) -> List[np.ndarray]:
    """Encode a list of text strings to embedding vectors."""
    provider = get_embedding_provider()
    return provider.encode(texts)


def embed_single(text: str) -> np.ndarray:
    """Convenience wrapper to embed a single text string."""
    provider = get_embedding_provider()
    results = provider.encode([text])
    return results[0]
