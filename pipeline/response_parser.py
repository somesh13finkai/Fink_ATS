"""
pipeline/response_parser.py — Phase 4: Parse and validate LLM JSON output.

Validates against the full Candidate Assessment Module schema (5 parts).
On failure: logs error, returns None — pipeline continues.
"""

import json
import logging
from typing import Optional, Any

logger = logging.getLogger(__name__)

# ── Required top-level keys ────────────────────────────────────────────────────
REQUIRED_KEYS = {
    "profile_tier",
    "snapshot",
    "tier_rationale",
    "scorecard",
    "overall_fit_score",
    "recommendation",
    "competency_analysis",
    "interview_guide",
    "decision_framework",
}

VALID_TIERS = {"JUNIOR", "MID-JUNIOR", "MID-LEVEL", "SENIOR", "LEADERSHIP"}
VALID_SIGNALS = {"Strong ✓", "Developing ✓", "Moderate", "Partial ~", "Gap ✗"}
VALID_MATCH_LABELS = {"✓✓ Direct", "✓ Strong", "✗ Gap"}


def _strip_markdown_fences(raw: str) -> str:
    """Remove ```json ... ``` fences that some models add despite instructions."""
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        # Remove first line (```json or ```) and last line (```)
        inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        raw = "\n".join(inner).strip()
    return raw


def _validate_scorecard(scorecard: Any) -> bool:
    if not isinstance(scorecard, list) or len(scorecard) < 4:
        return False
    required = {"dimension", "weight", "raw_score", "weighted_score", "signal"}
    for item in scorecard:
        if not isinstance(item, dict):
            return False
        if not required.issubset(item.keys()):
            return False
    return True


def _validate_competency(comp: Any) -> bool:
    if not isinstance(comp, list) or len(comp) < 1:
        return False
    required = {"dimension", "match_label", "narrative"}
    for item in comp:
        if not isinstance(item, dict):
            return False
        if not required.issubset(item.keys()):
            return False
    return True


def _validate_interview_guide(guide: Any) -> bool:
    if not isinstance(guide, dict):
        return False
    for round_key in ("screening", "hm_round", "founder_round"):
        if round_key not in guide:
            return False
        if not isinstance(guide[round_key], list):
            return False
    return True


def parse_and_validate(raw_response: str) -> Optional[dict]:
    """
    Parse LLM output and validate the full Candidate Assessment Module schema.

    Args:
        raw_response: Raw string from LLM (may contain markdown fences).

    Returns:
        Validated dict on success, None on any failure.
    """
    if not raw_response:
        logger.error("Empty LLM response — cannot parse.")
        return None

    # Strip potential markdown code fences
    clean = _strip_markdown_fences(raw_response)

    # JSON parse
    try:
        module = json.loads(clean)
    except json.JSONDecodeError as exc:
        logger.error("JSON parse error: %s | Raw snippet: %.200s", exc, clean)
        # BUG-HUNTING: Dump the failed JSON to disk so we can inspect the exact truncation or error
        with open("failed_raw_output.json", "w", encoding="utf-8") as f:
            f.write(clean)
        return None

    # Top-level key validation
    missing = REQUIRED_KEYS - module.keys()
    if missing:
        # Fallback: Sometimes the LLM incorrectly nests 'recommendation' inside 'decision_framework'
        if missing == {"recommendation"} and "decision_framework" in module:
            df = module["decision_framework"]
            if isinstance(df, dict):
                if "recommendation" in df:
                    module["recommendation"] = df["recommendation"]
                    missing.remove("recommendation")
                elif "label" in df:
                    module["recommendation"] = df["label"]
                    missing.remove("recommendation")
                    
        if missing:
            logger.error("Assessment module missing keys: %s", missing)
            # Dump the failed output to disk for debugging
            with open("failed_missing_keys.json", "w", encoding="utf-8") as f:
                json.dump(module, f, indent=2)
            return None

    # profile_tier
    if module["profile_tier"] not in VALID_TIERS:
        logger.warning("Unusual profile_tier value: %s", module["profile_tier"])

    # overall_fit_score must be numeric 0–10
    try:
        score = float(module["overall_fit_score"])
        if not (0.0 <= score <= 10.0):
            logger.warning("overall_fit_score out of range: %s", score)
        module["overall_fit_score"] = round(score, 2)
    except (TypeError, ValueError):
        logger.error("Invalid overall_fit_score: %s", module.get("overall_fit_score"))
        return None

    # scorecard
    if not _validate_scorecard(module["scorecard"]):
        logger.error("Scorecard validation failed.")
        return None

    # competency_analysis
    if not _validate_competency(module["competency_analysis"]):
        logger.error("Competency analysis validation failed.")
        return None

    # interview_guide
    if not _validate_interview_guide(module["interview_guide"]):
        logger.error("Interview guide validation failed.")
        return None

    # decision_framework — must be a non-empty string or dict
    if not module.get("decision_framework"):
        logger.error("Missing decision_framework.")
        return None

    return module
