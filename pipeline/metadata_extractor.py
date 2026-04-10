"""
pipeline/metadata_extractor.py — Phase 1: spaCy-based metadata extraction.

Extracts: email, phone, years_of_experience from raw resume text.
"""

import re
import logging
from typing import Optional
from datetime import datetime
from dateutil import parser as dateutil_parser
from dateutil.relativedelta import relativedelta

logger = logging.getLogger(__name__)

# ── Regex patterns ──────────────────────────────────────────────────────────────

EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
    re.IGNORECASE,
)

PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s\-.]?)?"          # optional country code
    r"(?:\(?\d{2,4}\)?[\s\-.]?)?"       # optional area code
    r"\d{3,4}[\s\-.]?\d{3,4}"           # main number
    r"(?:[\s\-.]?\d{1,4})?",            # optional extension
    re.IGNORECASE,
)

# Date range: "Jan 2019 – Mar 2022" / "2018 - 2021" / "March 2020 — Present"
DATE_RANGE_RE = re.compile(
    r"(?P<start>"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)?"
    r"\s*\d{4}"
    r")"
    r"\s*(?:–|—|-|to)\s*"
    r"(?P<end>"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)?"
    r"\s*(?:\d{4}|[Pp]resent|[Cc]urrent|[Nn]ow)"
    r")",
    re.IGNORECASE,
)


def extract_email(text: str) -> Optional[str]:
    """Return the first email address found in text, or None."""
    match = EMAIL_RE.search(text)
    return match.group(0).lower() if match else None


def extract_phone(text: str) -> Optional[str]:
    """Return the first phone number found in text, or None."""
    for match in PHONE_RE.finditer(text):
        candidate = match.group(0).strip()
        # Filter out noise — must have at least 7 digits
        digits = re.sub(r"\D", "", candidate)
        if len(digits) >= 7:
            return candidate
    return None


def _parse_date(date_str: str) -> Optional[datetime]:
    """Safely parse a possibly partial date string into a datetime."""
    date_str = date_str.strip()

    # Handle "present / current / now"
    if re.match(r"^(present|current|now)$", date_str, re.IGNORECASE):
        return datetime.now()

    # Year-only → first of that year
    if re.match(r"^\d{4}$", date_str):
        return datetime(int(date_str), 1, 1)

    try:
        return dateutil_parser.parse(date_str, default=datetime(2000, 1, 1))
    except Exception:
        return None


def calculate_years_of_experience(text: str) -> float:
    """
    Sum all non-overlapping date ranges found in the resume text.

    Returns:
        Total experience in years (float, rounded to 1 dp).
    """
    ranges = DATE_RANGE_RE.findall(text)
    total_months = 0

    for start_str, end_str in ranges:
        start = _parse_date(start_str)
        end = _parse_date(end_str)

        if start is None or end is None:
            continue
        if end < start:
            continue

        delta = relativedelta(end, start)
        months = delta.years * 12 + delta.months
        total_months += months

    return round(total_months / 12, 1)


def extract_metadata(text: str) -> dict:
    """
    Extract structured metadata from raw resume text.

    Args:
        text: Raw text extracted from resume.

    Returns:
        Dict with keys: email, phone, years_exp
    """
    if not text:
        return {"email": None, "phone": None, "years_exp": 0.0}

    return {
        "email": extract_email(text),
        "phone": extract_phone(text),
        "years_exp": calculate_years_of_experience(text),
    }
