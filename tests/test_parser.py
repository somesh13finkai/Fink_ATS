"""
tests/test_parser.py — Unit tests for resume_parser.py
"""

import pytest
from pathlib import Path
import tempfile
import os


def test_extract_text_pdf_missing_file():
    """Extracting a non-existent PDF returns None without crashing."""
    from pipeline.resume_parser import extract_text_pdf
    result = extract_text_pdf("/nonexistent/path/resume.pdf")
    assert result is None


def test_extract_text_docx_missing_file():
    """Extracting a non-existent DOCX returns None without crashing."""
    from pipeline.resume_parser import extract_text_docx
    result = extract_text_docx("/nonexistent/path/resume.docx")
    assert result is None


def test_extract_text_unsupported_format():
    """Unsupported file format returns None."""
    from pipeline.resume_parser import extract_text
    result = extract_text("/some/file.txt")
    assert result is None


def test_extract_text_docx_roundtrip():
    """Create a real DOCX and verify text extraction."""
    from docx import Document
    from pipeline.resume_parser import extract_text_docx

    doc = Document()
    doc.add_paragraph("Hello from DOCX test.")
    doc.add_paragraph("Second paragraph with content.")

    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
        path = f.name
        doc.save(path)

    try:
        text = extract_text_docx(path)
        assert text is not None
        assert "Hello from DOCX test." in text
        assert "Second paragraph with content." in text
    finally:
        os.unlink(path)
