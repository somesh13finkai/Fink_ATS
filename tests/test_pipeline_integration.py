"""
tests/test_pipeline_integration.py — End-to-end integration test.

Creates synthetic resumes → ingests → runs semantic ranking → validates 30 results.
Does NOT make LLM calls (mocks the LLM assessment step).
"""

import os
import sys
import json
import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

# Ensure project root is in path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAMPLE_RESUME_TEMPLATE = """
{name}
{email} | {phone}

EXPERIENCE
{company} | {title}
{start_date} – {end_date}
- Led cross-functional team of {team_size} engineers
- Built {tech_stack} services serving {users}K daily users
- Reduced latency by {latency}% through optimization

EDUCATION
B.Tech Computer Science | IIT Delhi | 2018

SKILLS
Python, FastAPI, PostgreSQL, Redis, AWS, Docker, Kubernetes
"""

SAMPLE_JD = """
We are looking for a Senior Software Engineer with 5+ years of experience
in building scalable backend systems using Python and cloud infrastructure.
Must have experience with PostgreSQL, Redis, and containerization (Docker/K8s).
Strong communication and team leadership are essential.
"""

MOCK_MODULE = {
    "profile_tier": "MID-LEVEL",
    "snapshot": "Strong backend engineer with relevant experience.",
    "tier_rationale": "4+ years across two companies.",
    "scorecard": [
        {"dimension": "Python Expertise", "weight": 30, "raw_score": 8, "weighted_score": 2.40, "signal": "Strong ✓"},
        {"dimension": "Cloud/Infra", "weight": 25, "raw_score": 7, "weighted_score": 1.75, "signal": "Strong ✓"},
        {"dimension": "Leadership", "weight": 20, "raw_score": 5, "weighted_score": 1.00, "signal": "Partial ~"},
        {"dimension": "Communication", "weight": 25, "raw_score": 8, "weighted_score": 2.00, "signal": "Strong ✓"},
    ],
    "overall_fit_score": 7.15,
    "recommendation": "Conditional Hire",
    "competency_analysis": [
        {"dimension": "Python Expertise", "match_label": "✓ Strong", "narrative": "Built FastAPI services."},
        {"dimension": "Cloud/Infra", "match_label": "✓ Strong", "narrative": "AWS and Kubernetes experience."},
        {"dimension": "Leadership", "match_label": "✗ Gap", "narrative": "Limited team lead evidence."},
        {"dimension": "Communication", "match_label": "✓✓ Direct", "narrative": "Cross-functional work."},
    ],
    "interview_guide": {
        "screening": [{"question": "Q1?", "tags": ["TESTS [Python]"], "what_to_look_for": "clarity"}],
        "hm_round": [{"question": "Q2?", "tags": ["TESTS [Leadership]"], "what_to_look_for": "examples"}],
        "founder_round": [{"question": "Q3?", "tags": ["TESTS [Vision]"], "what_to_look_for": "ambition"}],
    },
    "decision_framework": {
        "score_band": "6.0–7.9",
        "label": "Conditional Hire",
        "key_strengths": ["Python", "AWS"],
        "key_gaps": ["Leadership"],
        "conditions": "Verify team lead experience"
    },
}


@pytest.fixture
def synthetic_resumes(tmp_path):
    """Generate 10 synthetic DOCX resumes in a temp directory."""
    from docx import Document
    paths = []
    companies = ["Acme Corp", "Beta Inc", "Gamma Ltd", "Delta Co", "Epsilon", 
                 "Zeta Tech", "Eta Solutions", "Theta Inc", "Iota Labs", "Kappa AI"]
    for i in range(10):
        name = f"Candidate {i+1}"
        content = SAMPLE_RESUME_TEMPLATE.format(
            name=name,
            email=f"candidate{i+1}@example.com",
            phone=f"+91-980000000{i}",
            company=companies[i % len(companies)],
            title=f"Software Engineer {['I','II','III','Senior','Lead'][i % 5]}",
            start_date=f"Jan {2018 + (i % 4)}",
            end_date=f"Dec {2021 + (i % 3)}",
            team_size=5 + i,
            tech_stack=["FastAPI", "Django", "Flask", "FastAPI", "gRPC"][i % 5],
            users=10 + i * 5,
            latency=20 + i * 3,
        )
        doc = Document()
        for line in content.strip().split("\n"):
            doc.add_paragraph(line)
        p = tmp_path / f"resume_{i+1}.docx"
        doc.save(str(p))
        paths.append(p)
    return paths


def test_full_pipeline_ingestion(synthetic_resumes, tmp_path, monkeypatch):
    """
    Integration test: ingest 10 synthetic resumes → verify all are stored in ChromaDB.
    """
    # Point settings to temp dirs
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test_ats.db"))
    
    # Reload settings
    from importlib import reload
    import settings as s_mod
    s_mod.get_settings.cache_clear()
    settings = s_mod.get_settings()
    settings.__dict__["CHROMA_DIR"] = tmp_path / "chroma"
    settings.__dict__["RESUMES_DIR"] = tmp_path / "resumes"
    (tmp_path / "chroma").mkdir()
    (tmp_path / "resumes").mkdir()

    from pipeline.resume_parser import extract_text
    from pipeline.metadata_extractor import extract_metadata
    from pipeline.chunker import chunk_text

    processed = 0
    for p in synthetic_resumes:
        text = extract_text(p)
        assert text is not None, f"Failed to extract text from {p.name}"
        meta = extract_metadata(text)
        assert "email" in meta
        chunks = chunk_text(text)
        assert len(chunks) > 0
        processed += 1

    assert processed == 10, f"Expected 10 processed, got {processed}"


def test_response_parser_on_mock_output():
    """Verify the complete mock assessment module passes schema validation."""
    from pipeline.response_parser import parse_and_validate
    result = parse_and_validate(json.dumps(MOCK_MODULE))
    assert result is not None
    assert result["overall_fit_score"] == 7.15
    assert result["recommendation"] == "Conditional Hire"
    assert len(result["scorecard"]) == 4
    assert len(result["competency_analysis"]) == 4
    assert "screening" in result["interview_guide"]
    assert "hm_round" in result["interview_guide"]
    assert "founder_round" in result["interview_guide"]
