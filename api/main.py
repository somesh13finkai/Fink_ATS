"""
api/main.py — FastAPI application: all endpoints + BackgroundTask pipeline orchestration.
"""

import hashlib
import logging
import os
import time
from pathlib import Path
from typing import List

from fastapi import FastAPI, File, Form, UploadFile, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api.middleware import RequestLoggingMiddleware
from api.schemas import (
    IngestResponse, JobStatusResponse, RankRequest, RankResponse,
    ResultsResponse, CandidateSummary, AssessmentModuleResponse,
)
from pipeline.results_store import (
    init_db, get_db, create_job, get_job, update_job_status,
    save_result, get_results, get_result_module, log_error,
    SessionLocal,
)
from settings import get_settings

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

_settings = get_settings()

# ── App init ───────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Finkraft ATS RAG Pipeline",
    version="1.0.0",
    description="Internal ATS pipeline: ingest resumes → semantic rank → LLM assessment",
)
app.add_middleware(RequestLoggingMiddleware)


@app.on_event("startup")
def on_startup():
    init_db()
    _settings.RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    _settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("FastAPI started. DB and directories ready.")


# ── Background tasks ───────────────────────────────────────────────────────────

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _run_ingestion(job_id: str, file_paths: List[Path]):
    """
    Background task: parse → chunk → embed → upsert for each resume.
    Runs after files are saved to disk.
    """
    from pipeline.resume_parser import extract_text
    from pipeline.metadata_extractor import extract_metadata
    from pipeline.chunker import chunk_text
    from pipeline.embedder import encode
    from pipeline.vector_store import upsert_document

    db = SessionLocal()
    try:
        update_job_status(job_id, "running", db)

        for file_path in file_paths:
            filename = file_path.name
            try:
                raw_bytes = file_path.read_bytes()
                doc_id = _sha256(raw_bytes)

                # Phase 1: Extract text
                text = extract_text(file_path)
                if not text:
                    log_error(job_id, filename, "No text extracted — possibly image-only or corrupt.")
                    db.add(__import__('pipeline.results_store', fromlist=['Error']).Error(
                        job_id=job_id, filename=filename,
                        error_message="No text extracted."
                    ))
                    db.commit()
                    from pipeline.results_store import increment_job_counters
                    increment_job_counters(job_id, failed=1)
                    continue

                # Extract metadata
                meta = extract_metadata(text)
                metadata = {
                    "filename": filename,
                    "job_id": job_id,
                    "doc_id": doc_id,
                    "email": meta.get("email") or "",
                    "phone": meta.get("phone") or "",
                    "years_exp": float(meta.get("years_exp") or 0.0),
                }

                # Phase 2: Chunk + embed + upsert
                chunks = chunk_text(text)
                if not chunks:
                    log_error(job_id, filename, "Chunking produced zero chunks.")
                    from pipeline.results_store import increment_job_counters
                    increment_job_counters(job_id, failed=1)
                    continue

                embeddings = encode(chunks)
                upsert_document(
                    doc_id=doc_id,
                    chunks=chunks,
                    embeddings=embeddings,
                    metadata=metadata,
                    job_id=job_id,
                )

                from pipeline.results_store import increment_job_counters
                increment_job_counters(job_id, processed=1)
                logger.info("[%s] Ingested: %s (doc_id=%s)", job_id, filename, doc_id[:8])

            except Exception as exc:
                logger.exception("Ingestion error for %s: %s", filename, exc)
                log_error(job_id, filename, str(exc))
                from pipeline.results_store import increment_job_counters
                increment_job_counters(job_id, failed=1)

        update_job_status(job_id, "done", db)
        logger.info("[%s] Ingestion complete.", job_id)

    except Exception as exc:
        logger.exception("Fatal ingestion error for job %s: %s", job_id, exc)
        update_job_status(job_id, "failed", db)
    finally:
        db.close()


def _run_ranking(job_id: str, jd_text: str, provider: str, model: str, api_key: str):
    """
    Background task: embed JD → semantic search → LLM assessment for each of top-30.
    """
    from pipeline.ranker import rank_candidates
    from pipeline.llm_client import get_llm_client, assess_candidate
    from pipeline.response_parser import parse_and_validate
    from pipeline.docx_renderer import render_module
    from pathlib import Path

    db = SessionLocal()
    try:
        update_job_status(job_id, "running", db)
        start_ts = time.perf_counter()

        # Phase 3: Semantic search (zero LLM tokens)
        top_candidates = rank_candidates(jd_text=jd_text, job_id=job_id)
        if not top_candidates:
            logger.warning("[%s] No candidates returned from semantic search.", job_id)
            update_job_status(job_id, "done", db, duration_ms=0)
            return

        # Load system prompt
        prompt_path = Path("prompts/assess_v1.txt")
        system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

        # Phase 4: LLM assessment — one call per candidate
        llm = get_llm_client(provider=provider, model=model, api_key=api_key)

        for rank_idx, candidate in enumerate(top_candidates, start=1):
            doc_id = candidate["doc_id"]
            meta = candidate.get("metadata", {})
            filename = meta.get("filename", doc_id)
            resume_text = candidate.get("text", "")
            similarity_score = candidate.get("similarity_score", 0.0)

            try:
                raw_response = assess_candidate(
                    llm=llm,
                    resume_text=resume_text,
                    jd_text=jd_text,
                    system_prompt=system_prompt,
                )
                if not raw_response:
                    raise ValueError("Empty LLM response")

                module = parse_and_validate(raw_response)
                if not module:
                    raise ValueError("Schema validation failed")

                save_result(
                    job_id=job_id,
                    candidate_id=doc_id,
                    filename=filename,
                    similarity_score=similarity_score,
                    overall_fit_score=module.get("overall_fit_score", 0.0),
                    profile_tier=module.get("profile_tier", ""),
                    recommendation=module.get("recommendation", ""),
                    assessment_module=module,
                    rank=rank_idx,
                    db=db,
                )
                logger.info("[%s] Ranked #%d: %s (score=%.2f)", job_id, rank_idx, filename, module.get("overall_fit_score", 0))

            except Exception as exc:
                logger.error("[%s] Assessment failed for %s: %s", job_id, filename, exc)
                log_error(job_id, filename, f"Assessment failed: {exc}", db=db)

        duration_ms = int((time.perf_counter() - start_ts) * 1000)
        update_job_status(job_id, "done", db, duration_ms=duration_ms)
        logger.info("[%s] Ranking complete in %d ms.", job_id, duration_ms)

    except Exception as exc:
        logger.exception("Fatal ranking error for job %s: %s", job_id, exc)
        update_job_status(job_id, "failed", db)
    finally:
        db.close()


# ── Endpoints ──────────────────────────────────────────────────────────────────

@app.post("/api/ingest", response_model=IngestResponse)
async def ingest_resumes(
    background_tasks: BackgroundTasks,
    job_id: str = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    """
    Accepts up to 1000 PDF/DOCX files for a job.
    Saves files to disk and queues background ingestion.
    """
    job_dir = _settings.RESUMES_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: List[Path] = []
    for upload in files:
        if not upload.filename:
            continue
        dest = job_dir / upload.filename
        content = await upload.read()
        dest.write_bytes(content)
        saved_paths.append(dest)

    create_job(job_id=job_id, total_files=len(saved_paths), db=db)
    background_tasks.add_task(_run_ingestion, job_id, saved_paths)

    return IngestResponse(job_id=job_id, total_files=len(saved_paths), status="queued")


@app.get("/api/status/{job_id}", response_model=JobStatusResponse)
def job_status(job_id: str, db: Session = Depends(get_db)):
    """Return current ingestion/ranking status for a job."""
    job = get_job(job_id, db)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return JobStatusResponse(
        job_id=job.job_id,
        total_files=job.total_files,
        processed=job.processed,
        failed=job.failed,
        status=job.status,
    )


@app.post("/api/rank", response_model=RankResponse)
async def rank_job(request: RankRequest, background_tasks: BackgroundTasks):
    """
    Embed JD → semantic search → LLM assessment for top-30 candidates.
    Runs as a background task.
    """
    db = SessionLocal()
    try:
        job = get_job(request.job_id, db)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{request.job_id}' not found.")
        if job.status not in ("done", "queued"):
            raise HTTPException(
                status_code=400,
                detail=f"Job is in status '{job.status}'. Wait for ingestion to complete."
            )
        update_job_status(request.job_id, "queued", db)
    finally:
        db.close()

    background_tasks.add_task(
        _run_ranking,
        request.job_id,
        request.jd_text,
        request.provider,
        request.model,
        request.api_key,
    )
    return RankResponse(job_id=request.job_id, status="ranking_started")


@app.get("/api/results/{job_id}", response_model=ResultsResponse)
def get_job_results(job_id: str, db: Session = Depends(get_db)):
    """Return ranked summary list for a job."""
    results = get_results(job_id, db)
    candidates = [
        CandidateSummary(
            rank=r.rank,
            candidate_id=r.candidate_id,
            filename=r.filename,
            similarity_score=r.similarity_score,
            overall_fit_score=r.overall_fit_score,
            profile_tier=r.profile_tier,
            recommendation=r.recommendation,
        )
        for r in results
    ]
    return ResultsResponse(job_id=job_id, candidates=candidates)


@app.get("/api/results/{job_id}/{candidate_id}/module", response_model=AssessmentModuleResponse)
def get_candidate_module(job_id: str, candidate_id: str, db: Session = Depends(get_db)):
    """Return full Candidate Assessment Module JSON for one candidate."""
    module = get_result_module(job_id, candidate_id, db)
    if module is None:
        raise HTTPException(status_code=404, detail="Assessment module not found.")
    return AssessmentModuleResponse(job_id=job_id, candidate_id=candidate_id, module=module)


@app.get("/api/results/{job_id}/{candidate_id}/docx")
def download_candidate_docx(job_id: str, candidate_id: str, db: Session = Depends(get_db)):
    """Generate and stream a branded DOCX assessment report."""
    from pipeline.docx_renderer import render_module as render_docx
    import io

    module = get_result_module(job_id, candidate_id, db)
    if module is None:
        raise HTTPException(status_code=404, detail="Assessment module not found.")

    # Fetch candidate filename for the output file name
    from pipeline.results_store import Result
    result = db.query(Result).filter(
        Result.job_id == job_id, Result.candidate_id == candidate_id
    ).first()
    filename_stem = Path(result.filename).stem if result else candidate_id
    candidate_name = filename_stem.replace("_", " ").replace("-", " ")

    docx_bytes = render_docx(
        module=module,
        job_title=job_id.replace("-", " ").replace("_", " ").title(),
        candidate_name=candidate_name,
    )

    snake_name = candidate_name.lower().replace(" ", "_")
    snake_job = job_id.lower().replace(" ", "_").replace("-", "_")
    output_filename = f"{snake_name}_{snake_job}_assessment.docx"

    return StreamingResponse(
        io.BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={output_filename}"},
    )
