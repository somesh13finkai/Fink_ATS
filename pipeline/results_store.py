"""
pipeline/results_store.py — SQLite persistence via SQLAlchemy.

Tables: jobs, results, errors
All DB I/O for the pipeline flows through this module.
"""

import json
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    create_engine, Column, String, Integer, Float, Text, DateTime, ForeignKey
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()

DB_URL = f"sqlite:///{_settings.SQLITE_DB_PATH}"
engine = create_engine(DB_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


# ── ORM Models ─────────────────────────────────────────────────────────────────

class Job(Base):
    __tablename__ = "jobs"
    job_id = Column(String, primary_key=True, index=True)
    status = Column(String, default="queued")          # queued|running|done|failed
    total_files = Column(Integer, default=0)
    processed = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    token_usage_total = Column(Integer, default=0)
    duration_ms = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class Result(Base):
    __tablename__ = "results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String, ForeignKey("jobs.job_id"), index=True)
    candidate_id = Column(String, index=True)          # SHA-256 doc_id
    filename = Column(String)
    similarity_score = Column(Float, default=0.0)
    overall_fit_score = Column(Float, default=0.0)
    profile_tier = Column(String, default="")
    recommendation = Column(String, default="")
    assessment_module_json = Column(Text, default="{}")
    rank = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class Error(Base):
    __tablename__ = "errors"
    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String, ForeignKey("jobs.job_id"), index=True)
    filename = Column(String)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    """Create all tables if they do not exist."""
    Base.metadata.create_all(bind=engine)
    logger.info("Database initialised at: %s", _settings.SQLITE_DB_PATH)


def get_db() -> Session:
    """Yield a database session (use as context manager or FastAPI dependency)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Job helpers ────────────────────────────────────────────────────────────────

def create_job(job_id: str, total_files: int, db: Session) -> Job:
    job = Job(job_id=job_id, total_files=total_files, status="queued")
    db.merge(job)
    db.commit()
    return job


def get_job(job_id: str, db: Session) -> Optional[Job]:
    return db.query(Job).filter(Job.job_id == job_id).first()


def update_job_status(job_id: str, status: str, db: Session, **kwargs):
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        return
    job.status = status
    for k, v in kwargs.items():
        setattr(job, k, v)
    db.commit()


def increment_job_counters(job_id: str, processed: int = 0, failed: int = 0, db: Session = None):
    with SessionLocal() as s:
        job = s.query(Job).filter(Job.job_id == job_id).first()
        if job:
            job.processed += processed
            job.failed += failed
            s.commit()


# ── Result helpers ─────────────────────────────────────────────────────────────

def save_result(
    job_id: str,
    candidate_id: str,
    filename: str,
    similarity_score: float,
    overall_fit_score: float,
    profile_tier: str,
    recommendation: str,
    assessment_module: dict,
    rank: int,
    db: Session,
) -> Result:
    result = Result(
        job_id=job_id,
        candidate_id=candidate_id,
        filename=filename,
        similarity_score=round(similarity_score, 4),
        overall_fit_score=round(overall_fit_score, 2),
        profile_tier=profile_tier,
        recommendation=recommendation,
        assessment_module_json=json.dumps(assessment_module),
        rank=rank,
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


def get_results(job_id: str, db: Session) -> List[Result]:
    return (
        db.query(Result)
        .filter(Result.job_id == job_id)
        .order_by(Result.rank)
        .all()
    )


def get_result_module(job_id: str, candidate_id: str, db: Session) -> Optional[dict]:
    result = (
        db.query(Result)
        .filter(Result.job_id == job_id, Result.candidate_id == candidate_id)
        .first()
    )
    if result and result.assessment_module_json:
        return json.loads(result.assessment_module_json)
    return None


# ── Error helpers ──────────────────────────────────────────────────────────────

def log_error(job_id: str, filename: str, error_message: str, db: Session = None):
    """Log a pipeline error. Opens its own session if none provided."""
    if db is not None:
        db.add(Error(job_id=job_id, filename=filename, error_message=str(error_message)))
        db.commit()
    else:
        with SessionLocal() as s:
            s.add(Error(job_id=job_id, filename=filename, error_message=str(error_message)))
            s.commit()
