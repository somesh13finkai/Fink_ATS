"""
providers/base.py — Abstract Base Classes for all swappable providers.
All concrete implementations inherit from these ABCs.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any
import numpy as np


class EmbeddingProvider(ABC):
    """Abstract interface for text embedding models."""

    @abstractmethod
    def encode(self, texts: List[str]) -> List[np.ndarray]:
        """
        Encode a list of texts into embedding vectors.

        Args:
            texts: List of raw text strings to embed.

        Returns:
            List of numpy arrays, one per input text.
        """
        ...


class VectorStore(ABC):
    """Abstract interface for vector storage and retrieval."""

    @abstractmethod
    def upsert(
        self,
        doc_id: str,
        chunks: List[str],
        embeddings: List[np.ndarray],
        metadata: Dict[str, Any],
        collection_name: str,
    ) -> None:
        """
        Insert or update a document's chunks in the store.

        Args:
            doc_id:          SHA-256 hex of the raw file bytes (dedup key).
            chunks:          List of text chunks.
            embeddings:      Corresponding list of embedding vectors.
            metadata:        Dict of scalar metadata (filename, job_id, etc.).
            collection_name: Logical collection / namespace.
        """
        ...

    @abstractmethod
    def query(
        self,
        jd_vector: np.ndarray,
        collection_name: str,
        n_results: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Find n_results nearest neighbours to jd_vector.

        Returns:
            List of dicts: {doc_id, score, metadata, text}
        """
        ...


class LLMClient(ABC):
    """Abstract interface for all LLM provider clients."""

    @abstractmethod
    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        """
        Send a chat completion request.

        Args:
            system_prompt: System-level instructions.
            user_message:  User turn (resume + JD).
            max_tokens:    Response token budget.
            temperature:   Sampling temperature (0 = deterministic).

        Returns:
            Raw text response from the model.
        """
        ...

    @property
    def provider_name(self) -> str:
        """Human-readable provider identifier."""
        return self.__class__.__name__
