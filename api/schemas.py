"""
api/schemas.py — Pydantic request/response models for all API endpoints.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Any
from datetime import datetime


# ── Ingest ─────────────────────────────────────────────────────────────────────

class IngestResponse(BaseModel):
    job_id: str
    total_files: int
    status: str = "queued"


# ── Status ─────────────────────────────────────────────────────────────────────

class JobStatusResponse(BaseModel):
    job_id: str
    total_files: int
    processed: int
    failed: int
    status: str  # queued | running | done | failed


# ── Rank ───────────────────────────────────────────────────────────────────────

class RankRequest(BaseModel):
    job_id: str
    jd_text: str
    provider: str = Field(..., description="LLM provider: ollama|gemini|openai|anthropic|grok")
    model: str = Field(..., description="Model name, e.g. gemini-1.5-flash")
    api_key: str = Field(default="", description="API key (not required for Ollama)")
    zoho_sync: bool = Field(default=False, description="Whether to push scores back to Zoho Recruit")


class RankResponse(BaseModel):
    job_id: str
    status: str = "ranking_started"


# ── Results ────────────────────────────────────────────────────────────────────

class CandidateSummary(BaseModel):
    rank: int
    candidate_id: str
    filename: str
    similarity_score: float
    overall_fit_score: float
    profile_tier: str
    recommendation: str


class ResultsResponse(BaseModel):
    job_id: str
    candidates: List[CandidateSummary]


# ── Full Module ────────────────────────────────────────────────────────────────

class AssessmentModuleResponse(BaseModel):
    job_id: str
    candidate_id: str
    module: dict
