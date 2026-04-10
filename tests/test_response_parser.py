"""
tests/test_response_parser.py — Unit tests for response_parser.py
"""
import json
import pytest
from pipeline.response_parser import parse_and_validate, _strip_markdown_fences


VALID_MODULE = {
    "profile_tier": "MID-LEVEL",
    "snapshot": "Candidate has 4 years of full-stack experience at two B2B SaaS startups.",
    "tier_rationale": "Mid-level based on scope and tenure.",
    "scorecard": [
        {"dimension": "Technical Depth", "weight": 30, "raw_score": 7, "weighted_score": 2.10, "signal": "Strong ✓"},
        {"dimension": "Product Thinking", "weight": 25, "raw_score": 6, "weighted_score": 1.50, "signal": "Moderate"},
        {"dimension": "Leadership", "weight": 20, "raw_score": 5, "weighted_score": 1.00, "signal": "Partial ~"},
        {"dimension": "Communication", "weight": 25, "raw_score": 8, "weighted_score": 2.00, "signal": "Strong ✓"},
    ],
    "overall_fit_score": 6.60,
    "recommendation": "Conditional Hire",
    "competency_analysis": [
        {"dimension": "Technical Depth", "match_label": "✓ Strong", "narrative": "Candidate led API migration at Acme Corp in 2022."},
    ],
    "interview_guide": {
        "screening": [{"question": "Walk me through your last project.", "tags": ["TESTS [Initiative]"], "what_to_look_for": "Clear ownership."}],
        "hm_round": [{"question": "Describe a technical tradeoff you made.", "tags": ["TESTS [Technical Depth]"], "what_to_look_for": "Structured thinking."}],
        "founder_round": [{"question": "What motivates you at a startup?", "tags": ["TESTS [Culture Fit]"], "what_to_look_for": "Passion and clarity."}],
    },
    "decision_framework": {
        "score_band": "6.0–7.9",
        "label": "Conditional Hire",
        "key_strengths": ["Strong communication", "API expertise"],
        "key_gaps": ["Limited leadership experience"],
        "conditions": "Must demonstrate team lead experience in HM round."
    },
}


def test_valid_module_parses():
    raw = json.dumps(VALID_MODULE)
    result = parse_and_validate(raw)
    assert result is not None
    assert result["profile_tier"] == "MID-LEVEL"
    assert result["overall_fit_score"] == 6.60


def test_markdown_fences_stripped():
    raw = "```json\n" + json.dumps(VALID_MODULE) + "\n```"
    result = parse_and_validate(raw)
    assert result is not None


def test_missing_required_key_returns_none():
    broken = VALID_MODULE.copy()
    del broken["scorecard"]
    result = parse_and_validate(json.dumps(broken))
    assert result is None


def test_invalid_json_returns_none():
    result = parse_and_validate("not valid json {{{")
    assert result is None


def test_empty_response_returns_none():
    result = parse_and_validate("")
    assert result is None
    result = parse_and_validate(None)
    assert result is None


def test_invalid_fit_score_returns_none():
    bad = VALID_MODULE.copy()
    bad["overall_fit_score"] = "not_a_number"
    result = parse_and_validate(json.dumps(bad))
    assert result is None


def test_out_of_range_fit_score_allowed_with_warning():
    """Out of range score still parses but is warned — does not crash."""
    over = VALID_MODULE.copy()
    over["overall_fit_score"] = 11.5
    result = parse_and_validate(json.dumps(over))
    # Parser still returns result (just warns), since score is numeric
    assert result is not None


def test_strip_markdown_fences():
    raw = "```json\n{\"key\": 1}\n```"
    assert _strip_markdown_fences(raw) == '{"key": 1}'
    raw2 = '{"key": 1}'
    assert _strip_markdown_fences(raw2) == '{"key": 1}'
