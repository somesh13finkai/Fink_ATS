"""
pipeline/chunker.py — Phase 2: Text chunking via LangChain.

Uses RecursiveCharacterTextSplitter with chunk_size=512, chunk_overlap=50.
"""

import logging
from typing import List
from langchain_text_splitters import RecursiveCharacterTextSplitter
from settings import get_settings

logger = logging.getLogger(__name__)

_settings = get_settings()

# Singleton splitter — instantiated once at module load
_splitter = RecursiveCharacterTextSplitter(
    chunk_size=_settings.CHUNK_SIZE,
    chunk_overlap=_settings.CHUNK_OVERLAP,
    length_function=len,
    separators=["\n\n", "\n", " ", ""],
)


def chunk_text(text: str) -> List[str]:
    """
    Split raw resume text into overlapping chunks.

    Args:
        text: Raw extracted text from a resume.

    Returns:
        List of chunk strings. Empty list if text is empty.
    """
    if not text or not text.strip():
        logger.warning("Received empty text for chunking — returning empty list.")
        return []

    chunks = _splitter.split_text(text)
    logger.debug("Chunked text into %d pieces (size=%d, overlap=%d)",
                 len(chunks), _settings.CHUNK_SIZE, _settings.CHUNK_OVERLAP)
    return chunks
