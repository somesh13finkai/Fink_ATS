"""
tests/test_metadata.py — Unit tests for metadata_extractor.py
"""

import pytest
from pipeline.metadata_extractor import extract_email, extract_phone, calculate_years_of_experience, extract_metadata


def test_extract_email_basic():
    text = "Contact me at john.doe@example.com for details."
    assert extract_email(text) == "john.doe@example.com"


def test_extract_email_none():
    text = "No email addresses in this text."
    assert extract_email(text) is None


def test_extract_phone_basic():
    text = "Call us at +1-800-555-1234 or (415) 867-5309"
    phone = extract_phone(text)
    assert phone is not None
    digits = "".join(c for c in phone if c.isdigit())
    assert len(digits) >= 7


def test_extract_phone_none():
    text = "No phone numbers here, just text."
    assert extract_phone(text) is None


def test_years_experience_basic():
    text = """
    Software Engineer at Acme Corp
    Jan 2019 – Dec 2020
    Senior Engineer at BetaCo
    Jan 2021 – Dec 2022
    """
    years = calculate_years_of_experience(text)
    assert years >= 3.0  # ~2 years per range


def test_years_experience_present():
    text = "Product Manager at XYZ\nMar 2022 - Present"
    years = calculate_years_of_experience(text)
    assert years >= 1.0  # At least 1 year as of 2026


def test_years_experience_no_dates():
    text = "John Doe is a software engineer with extensive experience."
    years = calculate_years_of_experience(text)
    assert years == 0.0


def test_extract_metadata_full():
    text = """
    Jane Smith
    jane.smith@startup.io | +91-9876543210
    Engineer at Acme: Jan 2020 – Dec 2022
    Senior Engineer at BetaCo: Jan 2023 – Present
    """
    meta = extract_metadata(text)
    assert meta["email"] == "jane.smith@startup.io"
    assert meta["phone"] is not None
    assert meta["years_exp"] > 0


def test_extract_metadata_empty():
    meta = extract_metadata("")
    assert meta["email"] is None
    assert meta["phone"] is None
    assert meta["years_exp"] == 0.0
