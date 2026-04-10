"""
providers/vector_chroma.py — ChromaDB implementation of VectorStore ABC.

Persists data to /data/chroma/ directory.
SHA-256 doc_id is used as ChromaDB document ID — guarantees idempotent upsert.
"""

import logging
import numpy as np
from typing import List, Dict, Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from providers.base import VectorStore
from settings import get_settings

logger = logging.getLogger(__name__)

_settings = get_settings()


class ChromaVectorStore(VectorStore):
    """
    ChromaDB-backed vector store with persistent local storage.
    """

    def __init__(self):
        chroma_path = str(_settings.CHROMA_DIR)
        logger.info("Initialising ChromaDB at: %s", chroma_path)
        self._client = chromadb.PersistentClient(
            path=chroma_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collections: Dict[str, Any] = {}

    def _get_collection(self, collection_name: str):
        if collection_name not in self._collections:
            self._collections[collection_name] = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[collection_name]

    def upsert(
        self,
        doc_id: str,
        chunks: List[str],
        embeddings: List[np.ndarray],
        metadata: Dict[str, Any],
        collection_name: str,
    ) -> None:
        """
        Upsert all chunks for a document. Chunk IDs = f"{doc_id}_{i}".
        Re-uploading the same file (same SHA-256) overwrites existing vectors.
        """
        if not chunks:
            logger.warning("No chunks to upsert for doc_id=%s", doc_id)
            return

        collection = self._get_collection(collection_name)

        ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
        embeddings_list = [emb.tolist() for emb in embeddings]

        # Flatten metadata values to scalar types (ChromaDB requirement)
        safe_meta = {
            k: (str(v) if not isinstance(v, (str, int, float, bool)) else v)
            for k, v in metadata.items()
        }
        metadatas = [{**safe_meta, "chunk_index": i} for i in range(len(chunks))]

        collection.upsert(
            ids=ids,
            embeddings=embeddings_list,
            documents=chunks,
            metadatas=metadatas,
        )
        logger.debug("Upserted %d chunks for doc_id=%s into '%s'", len(chunks), doc_id, collection_name)

    def query(
        self,
        jd_vector: np.ndarray,
        collection_name: str,
        n_results: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Query the collection for the n_results closest chunks to jd_vector.

        Returns:
            List of {doc_id, score, metadata, text} dicts, deduplicated by doc_id.
            Score is cosine similarity (0–1, higher = more similar).
        """
        collection = self._get_collection(collection_name)
        count = collection.count()
        if count == 0:
            logger.warning("Collection '%s' is empty.", collection_name)
            return []

        # Fetch more than needed to allow dedup by doc_id
        fetch_n = min(n_results * 5, count)

        results = collection.query(
            query_embeddings=[jd_vector.tolist()],
            n_results=fetch_n,
            include=["documents", "metadatas", "distances"],
        )

        seen_doc_ids: set = set()
        output: List[Dict[str, Any]] = []

        ids = results["ids"][0]
        docs = results["documents"][0]
        metas = results["metadatas"][0]
        dists = results["distances"][0]

        for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
            # chunk_id format: "{doc_id}_{i}"
            parts = chunk_id.rsplit("_", 1)
            doc_id = parts[0] if len(parts) == 2 else chunk_id

            if doc_id in seen_doc_ids:
                continue

            seen_doc_ids.add(doc_id)
            # ChromaDB cosine distance → similarity: score = 1 - distance
            similarity = float(1.0 - dist)

            output.append({
                "doc_id": doc_id,
                "score": round(similarity, 4),
                "metadata": meta,
                "text": doc,
            })

            if len(output) >= n_results:
                break

        return output


# Module-level singleton
_store_instance: ChromaVectorStore | None = None


def get_vector_store() -> ChromaVectorStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = ChromaVectorStore()
    return _store_instance
