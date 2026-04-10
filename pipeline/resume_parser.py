"""
pipeline/resume_parser.py — Phase 1: Resume text extraction.

Supports PDF (via PyMuPDF) and DOCX (via python-docx).
Corrupt or image-only files are caught and logged — pipeline never crashes.
"""

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def extract_text_pdf(path: str | Path) -> Optional[str]:
    """
    Extract text from a PDF file using PyMuPDF (fitz).

    Args:
        path: Absolute path to the PDF file.

    Returns:
        Extracted plain text, or None if extraction fails.

    Raises:
        Never raises — all exceptions are caught and logged.
    """
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(path))
        pages_text = []
        for page_num, page in enumerate(doc):
            text = page.get_text("text")
            if text:
                pages_text.append(text)

        doc.close()

        if not pages_text:
            logger.warning(
                "PDF appears to be image-only or empty: %s", path
            )
            return None

        return "\n".join(pages_text).strip()

    except Exception as exc:
        logger.error("Failed to parse PDF %s: %s", path, exc)
        return None


def extract_text_docx(path: str | Path) -> Optional[str]:
    """
    Extract text from a DOCX file using python-docx.

    Args:
        path: Absolute path to the DOCX file.

    Returns:
        Extracted plain text, or None if extraction fails.

    Raises:
        Never raises — all exceptions are caught and logged.
    """
    try:
        from docx import Document

        doc = Document(str(path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

        # Also extract text from tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        paragraphs.append(cell_text)

        if not paragraphs:
            logger.warning("DOCX appears to be empty: %s", path)
            return None

        return "\n".join(paragraphs).strip()

    except Exception as exc:
        logger.error("Failed to parse DOCX %s: %s", path, exc)
        return None


def extract_text(path: str | Path) -> Optional[str]:
    """
    Auto-detect file format and extract text.

    Args:
        path: Absolute path to PDF or DOCX file.

    Returns:
        Raw text string, or None on failure.
    """
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return extract_text_pdf(path)
    elif suffix in (".docx", ".doc"):
        return extract_text_docx(path)
    else:
        logger.error("Unsupported file format: %s", suffix)
        return None
