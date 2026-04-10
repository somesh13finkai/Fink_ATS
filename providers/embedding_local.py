"""
providers/embedding_local.py — Local sentence-transformer embedding provider.

Loads all-MiniLM-L6-v2 once at startup (singleton pattern).
"""

import logging
import numpy as np
from typing import List
from providers.base import EmbeddingProvider
from settings import get_settings

logger = logging.getLogger(__name__)


class LocalEmbeddingProvider(EmbeddingProvider):
    """
    Wraps sentence-transformers/all-MiniLM-L6-v2 behind the EmbeddingProvider ABC.
    Model is loaded once and shared across the process lifetime.
    """

    _instance: "LocalEmbeddingProvider | None" = None
    _model = None

    def __new__(cls) -> "LocalEmbeddingProvider":
        """Singleton: only one instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer
        settings = get_settings()
        logger.info("Loading embedding model: %s", settings.EMBEDDING_MODEL)
        self._model = SentenceTransformer(settings.EMBEDDING_MODEL)
        logger.info("Embedding model loaded.")

    def encode(self, texts: List[str]) -> List[np.ndarray]:
        """
        Encode texts to 384-dim embeddings (all-MiniLM-L6-v2 output size).

        Args:
            texts: Non-empty list of text strings.

        Returns:
            List of numpy float32 arrays, shape (384,).
        """
        self._load_model()
        if not texts:
            return []
        embeddings = self._model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return [emb for emb in embeddings]


def get_embedding_provider() -> LocalEmbeddingProvider:
    """Return the singleton LocalEmbeddingProvider instance."""
    return LocalEmbeddingProvider()
