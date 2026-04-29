"""
api/main.py — FastAPI application: all endpoints + BackgroundTask pipeline orchestration.
"""

import hashlib
import logging
import os
import time
import asyncio
from pathlib import Path
from typing import List, Optional, Dict, Any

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
from pydantic import BaseModel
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


def _run_ingestion(job_id: str, file_paths: List[Path], zoho_id_map: Optional[Dict[str, str]] = None):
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

                logger.info("[%s] 📄 Extracting text from file: %s", job_id, filename)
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
                    "zoho_candidate_id": zoho_id_map.get(filename) if zoho_id_map else None
                }

                # Phase 2: Chunk + embed + upsert
                chunks = chunk_text(text)
                if not chunks:
                    log_error(job_id, filename, "Chunking produced zero chunks.")
                    from pipeline.results_store import increment_job_counters
                    increment_job_counters(job_id, failed=1)
                    continue

                logger.info("[%s] 🧠 Generating embeddings for %d chunks of %s...", job_id, len(chunks), filename)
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


async def _run_zoho_orchestration(zoho_job_id: str):
    """
    Background Task: 
    Connects to Zoho Recruit -> Fetches JD -> Fetches Candidates -> Downloads PDFs -> Triggers Embedding Ingestion.
    """
    from providers.zoho_client import ZohoClient
    db = SessionLocal()
    
    try:
        logger.info("[%s] 🌐 Starting Zoho Recruit Orchestration Pipe...", zoho_job_id)
        update_job_status(zoho_job_id, "running", db)
        
        async with ZohoClient() as client:
            # 1. Fetch Job Description and save to file locally
            jd_text = await client.get_job_description(zoho_job_id)
            if jd_text:
                job_dir = _settings.RESUMES_DIR / zoho_job_id
                job_dir.mkdir(parents=True, exist_ok=True)
                (job_dir / "zoho_job_description.txt").write_text(jd_text, encoding="utf-8")
                logger.info("[%s] Downloaded Job Description.", zoho_job_id)
                
            # 2. Fetch Candidates
            candidates = await client.get_candidates_for_job(zoho_job_id)
            if not candidates:
                logger.info("[%s] No candidates found associated with this job.", zoho_job_id)
                update_job_status(zoho_job_id, "done", db)
                return
                
            logger.info("[%s] Found %d associated candidates. Starting async downloads...", zoho_job_id, len(candidates))
            
            # 3. Download Resume Attachments (Async with controlled concurrency)
            # Default concurrency is 10 as set in the method
            saved_paths_with_ids = await client.download_all_resumes_async(candidates, zoho_job_id)
            
            # Reconstruct zoho_id_map for ingestion
            zoho_id_map: Dict[str, str] = {path.name: cid for path, cid in saved_paths_with_ids}
            saved_paths = [path for path, cid in saved_paths_with_ids]

        # 4. Trigger Internal Pipeline
        if saved_paths:
            logger.info("[%s] Successfully downloaded %d resumes. Bridging to internal Vector Engine...", zoho_job_id, len(saved_paths))
            # Hand over to the primary ingestion function on a background thread
            await asyncio.to_thread(_run_ingestion, zoho_job_id, saved_paths, zoho_id_map)
        else:
            logger.warning("[%s] No valid attachments found to ingest.", zoho_job_id)
            update_job_status(zoho_job_id, "done", db)
            
    except Exception as exc:
        logger.exception("Fatal error orchestrating Zoho for job %s: %s", zoho_job_id, exc)
        update_job_status(zoho_job_id, "failed", db)
    finally:
        db.close()


async def _run_ranking(job_id: str, jd_text: str, provider: str, model: str, api_key: str, zoho_sync: bool = False):
    """
    Background task: embed JD → semantic search → LLM assessment for each of top-30.
    """
    from pipeline.ranker import rank_candidates
    from pipeline.llm_client import get_llm_client, assess_candidate
    from pipeline.response_parser import parse_and_validate
    from pipeline.docx_renderer import render_module
    from providers.zoho_client import ZohoClient
    from providers.vector_chroma import get_vector_store
    from pathlib import Path

    db = SessionLocal()
    try:
        # Clear previous results so they don't pile up on re-runs
        from pipeline.results_store import Result
        db.query(Result).filter(Result.job_id == job_id).delete()
        db.commit()
        
        update_job_status(job_id, "running", db)
        start_ts = time.perf_counter()
        
        logger.info("[%s] 🚀 Started Ranking Pipeline. Processing JD (%d characters)...", job_id, len(jd_text))

        # Phase 3: Semantic search (CPU bound)
        top_candidates = await asyncio.to_thread(rank_candidates, jd_text=jd_text, job_id=job_id)
        if not top_candidates:
            logger.warning("[%s] No candidates returned from semantic search.", job_id)
            update_job_status(job_id, "done", db, duration_ms=0)
            return

        # Load system prompt
        prompt_path = Path("prompts/assess_v1.txt")
        system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

        # Prepare vector store for full-text retrieval
        vector_store = get_vector_store()
        collection_name = f"{_settings.CHROMA_COLLECTION_PREFIX}_{job_id}"

        logger.info("[%s] 🎯 Semantic search retrieved %d candidates. Starting LLM Assessment...", job_id, len(top_candidates))

        async with ZohoClient() as zoho_client:
            # Phase 4: LLM assessment — one call per candidate
            llm = get_llm_client(provider=provider, model=model, api_key=api_key)
            logger.info("[%s] 🤖 Initialized LLM Client: %s | Model: %s", job_id, provider.upper(), model)

            total_input_tokens = 0
            total_output_tokens = 0
            candidate_logs = []

            for rank_idx, candidate in enumerate(top_candidates, start=1):
                doc_id = candidate["doc_id"]
                meta = candidate.get("metadata", {})
                filename = meta.get("filename", doc_id)
                similarity_score = candidate.get("similarity_score", 0.0)

                # ── Full-text retrieval fix ───────────────────────────────────
                # Reassemble the full resume from all stored chunks so the LLM
                # evaluates the candidate's complete career history, not just
                # the one chunk that happened to match semantically.
                full_resume_text = await asyncio.to_thread(
                    vector_store.get_full_text, doc_id, collection_name
                )
                resume_text = full_resume_text if full_resume_text else candidate.get("text", "")
                logger.info(
                    "[%s] 📄 Full resume retrieved for %s (%d chars)",
                    job_id, filename, len(resume_text),
                )
                # ─────────────────────────────────────────────────────────────

                try:
                    logger.info("[%s] ⏳ Assessing Candidate #%d: %s... (Waiting for LLM response)", job_id, rank_idx, filename)
                    raw_response = await asyncio.to_thread(
                        assess_candidate,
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

                    # --- Zoho Sync ---
                    if zoho_sync:
                        try:
                            fit_score = module.get("overall_fit_score", 0.0)
                            tier = module.get("profile_tier", "Uncategorized")
                            rec = module.get("recommendation", "")
                            
                            # Use Zoho ID if it was stored during ingestion
                            zoho_id = meta.get("zoho_candidate_id") or doc_id
                            
                            # Write Score
                            await zoho_client.write_ats_score_to_zoho(
                                candidate_id=zoho_id,
                                overall_fit_score=fit_score,
                                profile_tier=tier,
                                recommendation=rec
                            )
                            
                            # Auto-move candidates exceeding 7.5/10.0 threshold
                            # TESTING THRESHOLD: lowered to 1.0 to verify stage routing works.
                            # Restore to 7.5 (or desired production value) after testing.
                            if fit_score >= 1.0:
                                tier_upper = tier.upper()
                                if "SENIOR" in tier_upper:
                                    stage = "Interview-to-be-Scheduled"
                                elif "MID" in tier_upper:
                                    stage = "Qualified"
                                elif "JUNIOR" in tier_upper:
                                    stage = "Waiting-for-Evaluation"
                                else:
                                    stage = "Qualified"

                                await zoho_client.update_application_status(job_id, zoho_id, stage)
                                
                        except Exception as zerr:
                            logger.error("[%s] Zoho Sync failed for %s: %s", job_id, filename, zerr)

                    # Track approximate tokens
                    in_tok = len(system_prompt + jd_text + resume_text) // 4
                    out_tok = len(raw_response) // 4
                    total_input_tokens += in_tok
                    total_output_tokens += out_tok
                    candidate_logs.append({
                        "filename": filename,
                        "input_tokens": in_tok,
                        "output_tokens": out_tok
                    })

                except Exception as exc:
                    logger.error("[%s] Assessment failed for %s: %s", job_id, filename, exc)
                    log_error(job_id, filename, f"Assessment failed: {exc}", db=db)

        duration_ms = int((time.perf_counter() - start_ts) * 1000)
        update_job_status(job_id, "done", db, duration_ms=duration_ms)
        logger.info("[%s] Ranking complete in %d ms.", job_id, duration_ms)

        # ── COST PROJECTIONS ──────────────────────────────────────────────────
        if candidate_logs:
            avg_in = sum(c["input_tokens"] for c in candidate_logs) / len(candidate_logs)
            avg_out = sum(c["output_tokens"] for c in candidate_logs) / len(candidate_logs)
            
            # Pricing table ($ per 1M tokens)
            pricing = {
                "Anthropic (Claude 3 Haiku)": {"in": 0.25, "out": 1.25},
                "OpenAI (GPT-4o-mini)": {"in": 0.15, "out": 0.60},
                "Google (Gemini 1.5 Flash)": {"in": 0.075, "out": 0.30},
                "Grok (Beta)": {"in": 5.00, "out": 15.00},
                "Ollama (Local)": {"in": 0.0, "out": 0.0},
            }
            
            import datetime
            report = f"## Job Run: {job_id} | Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            report += f"**Model Used:** {model} | **Provider:** {provider.capitalize()}\n\n"
            report += "### Candidates Assessed\n\n"
            report += "| Filename | Input Tokens | Output Tokens |\n|---|---|---|\n"
            for c in candidate_logs:
                report += f"| {c['filename']} | {c['input_tokens']:,} | {c['output_tokens']:,} |\n"
            
            report += f"\n**Averages per candidate:** {int(avg_in):,} Input | {int(avg_out):,} Output\n\n"
            report += "### Projected Cost for 3,000 Candidates\n\n"
            report += "| Provider (Cheapest Models) | Projected Cost (USD) |\n|---|---|\n"
            
            for prov_name, rates in pricing.items():
                cost_in = (avg_in / 1_000_000) * rates["in"] * 3000
                cost_out = (avg_out / 1_000_000) * rates["out"] * 3000
                total_cost = cost_in + cost_out
                report += f"| {prov_name} | ${total_cost:,.2f} |\n"
            
            report += "\n---\n\n"
            
            out_file = Path("token_cost_projections.md")
            if not out_file.exists():
                out_file.write_text("# Token Cost Projections (Finkraft ATS)\n\n", encoding="utf-8")
            with open(out_file, "a", encoding="utf-8") as f:
                f.write(report)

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
    if len(job_id) > 100:
        raise HTTPException(
            status_code=400,
            detail="Job ID is too long. Did you paste the job description by mistake? Keep it under 100 characters."
        )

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


class ZohoIngestRequest(BaseModel):
    zoho_job_id: str

@app.post("/api/zoho/ingest")
async def ingest_zoho_job(request: ZohoIngestRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Triggers the full Zoho Recruit ingestion pipeline for a Job Opening ID.
    Downloads the JD & Resumes, then queues them for local vector ingestion.
    """
    zoho_job_id = request.zoho_job_id
    
    # Create an initial job record so status polling works immediately
    job = get_job(zoho_job_id, db)
    if not job:
        create_job(job_id=zoho_job_id, total_files=0, db=db)
    else:
        # Reset counters for fresh ingestion so they don't accumulate across runs
        job.total_files = 0
        job.processed = 0
        job.failed = 0
        job.status = "queued"
        db.commit()
        
    background_tasks.add_task(_run_zoho_orchestration, zoho_job_id)

    return {"job_id": zoho_job_id, "status": "zoho_extraction_queued"}


class LocalIngestRequest(BaseModel):
    job_id: str

@app.post("/api/local/ingest")
async def local_ingest_endpoint(
    request: LocalIngestRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Triggers ingestion for files already present in the job directory on disk.
    Useful for resuming after a partial Zoho download or a crash.
    """
    job_id = request.job_id
    job_dir = _settings.RESUMES_DIR / job_id
    
    if not job_dir.exists():
        raise HTTPException(status_code=404, detail=f"Job directory '{job_dir}' not found.")
        
    # Gather all PDF/DOCX files
    file_paths = []
    for ext in ["*.pdf", "*.docx", "*.DOCX", "*.PDF"]:
        file_paths.extend(list(job_dir.glob(ext)))
        
    if not file_paths:
        raise HTTPException(status_code=400, detail="No resumes found in the job directory.")
        
    # Ensure job record exists
    job = get_job(job_id, db)
    if not job:
        create_job(job_id=job_id, total_files=len(file_paths), db=db)
    else:
        # Update total files if it was zero
        from pipeline.results_store import Job
        db_job = db.query(Job).filter(Job.job_id == job_id).first()
        if db_job and db_job.total_files == 0:
            db_job.total_files = len(file_paths)
            db.commit()

    logger.info("[%s] 📂 Triggering manual local ingestion for %d files.", job_id, len(file_paths))
    background_tasks.add_task(_run_ingestion, job_id, file_paths)
    
@app.post("/api/local/rank")
async def local_rank_endpoint(
    request: LocalIngestRequest, # Reusing the same schema with job_id
    background_tasks: BackgroundTasks
):
    """
    Triggers ranking using the Job Description already saved to disk.
    Avoids having to paste the JD text in a large request.
    """
    job_id = request.job_id
    job_dir = _settings.RESUMES_DIR / job_id
    jd_path = job_dir / "zoho_job_description.txt"
    
    if not jd_path.exists():
        raise HTTPException(
            status_code=404, 
            detail=f"Job description file not found at {jd_path}. Ensure you ran ingestion first."
        )
        
    jd_text = jd_path.read_text(encoding="utf-8")
    
    # Use existing rank logic (async)
    from settings import get_settings
    settings = get_settings()
    
    # Trigger ranking with defaults (or we could expose more fields in LocalRankRequest)
    # Reusing ANTHROPIC key from environment
    background_tasks.add_task(
        _run_ranking,
        job_id,
        jd_text,
        provider="anthropic",
        model="claude-3-haiku-20240307",
        api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        zoho_sync=True
    )
    
    return {"job_id": job_id, "status": "local_ranking_queued", "model": "claude-3-haiku-20240307"}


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
        request.zoho_sync,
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
