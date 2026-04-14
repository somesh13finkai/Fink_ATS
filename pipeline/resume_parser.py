"""
pipeline/resume_parser.py — Phase 1: Resume text extraction.

Supports PDF (via PyMuPDF) and DOCX (via python-docx).
Corrupt or image-only files are caught and logged — pipeline never crashes.
"""

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_OCR_READER = None

def get_ocr_reader():
    global _OCR_READER
    if _OCR_READER is None:
        import logging
        logging.getLogger(__name__).info("Initializing EasyOCR Model (this happens once)...")
        import easyocr
        import torch
        use_gpu = torch.backends.mps.is_available() or torch.cuda.is_available()
        _OCR_READER = easyocr.Reader(['en'], gpu=use_gpu)
    return _OCR_READER


def extract_text_ocr(path: str | Path) -> Optional[str]:
    """
    Fallback OCR using pyMuPDF to render pages to images and EasyOCR to read text.
    """
    try:
        import fitz
        import numpy as np
        
        reader = get_ocr_reader()
        doc = fitz.open(str(path))
        extracted_text = []

        for page in doc:
            pix = page.get_pixmap()
            
            # Convert pixmap to numpy array
            if pix.n == 1:
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w)
            elif pix.n == 3: # RGB
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
            elif pix.n == 4: # RGBA
                import cv2
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 4)
                img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
            else:
                logger.warning("Unsupported pixmap format: %d channels for %s", pix.n, path)
                continue
                
            results = reader.readtext(img, detail=0, paragraph=True)
            extracted_text.extend(results)

        doc.close()
        
        text = "\n".join(extracted_text).strip()
        if not text:
            return None
            
        return text

    except Exception as exc:
        logger.error("EasyOCR fallback failed for %s: %s", path, exc)
        return None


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
            logger.warning("PDF %s appears to be image-only. Attempting EasyOCR fallback...", path)
            return extract_text_ocr(path)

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
