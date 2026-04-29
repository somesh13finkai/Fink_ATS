# Finkraft Internal ATS RAG Pipeline

> **AI-powered resume ranking and candidate assessment system**
> Built for Finkraft internal recruiting — evaluates candidates against a JD in 4 phases: ingest → vectorize → semantic rank → LLM assessment.

---

## Architecture

```
Resumes (Manual PDF/DOCX or Zoho Recruit)
       ↓ Phase 1: Parse + Metadata Extract
       ↓ Phase 2: Chunk + Embed (local, all-MiniLM-L6-v2) → ChromaDB
JD Text (Manual or Zoho Recruit)
       ↓ Phase 3: Embed JD → Cosine Search → Top 30 (ZERO LLM tokens)
       ↓ Phase 4: LLM Assessment per candidate → JSON schema validation
               ↓
         SQLite (results) → FastAPI → Streamlit UI / Zoho Write-back
```

---

## Startup (Step-by-Step)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Download spaCy Model
```bash
python -m spacy download en_core_web_sm
```

### 3. Configure Environment
```bash
cp .env.example .env
# Edit .env — add your Zoho credentials:
# ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN, ZOHO_DC
```

### 4. Start FastAPI Backend
```bash
uvicorn api.main:app --reload --port 8000
```

### 5. Start Streamlit UI (new terminal)
```bash
streamlit run app.py
```

### 6. Open the UI
```
http://localhost:8501
```

---

## Usage Workflow

| Step | Action | Where |
|------|--------|--------|
| 1 | Configure Zoho Credentials in `.env` | Local Files |
| 2 | Select LLM provider, model, API key | Sidebar |
| 3 | Enter Zoho Job ID (e.g. `509822000009650201`) | Tab 1 |
| 4 | Click **Ingest from Zoho** (or manual upload) | Tab 1 |
| 5 | Monitor progress bar (Zoho JD + Resumes flow) | Tab 1 |
| 6 | Semantic Search & Ranking (Top 30) | Tab 2 |
| 7 | View results and **Push to Zoho** updates | Tab 3 |

---

## Zoho Recruit Integration (Live)

The pipeline now features a deep implementation of the Zoho Recruit v2 API:

- **Automated Ingestion**: Fetch Job Description and all associated Candidate resumes with one click/API call.
- **Smart Attachment Picking**: Automatically identifies the best Resume/CV from multiple candidate attachments.
- **Full Profile Enrichment**: Pulls candidate metadata (name, email, phone, exp) directly from Zoho.
- **Bidirectional Sync**:
    - **Write-back Score**: Pushes the matching score and tier to Zoho custom fields (`ATS_Fit_Score`, `ATS_Profile_Tier`).
    - **Pipeline Movement**: Moves candidates across hiring stages (e.g., from `Applied` to `Screening` or `Interview`) directly from the ATS.

---

## Supported LLM Providers

| Provider | Model Examples | API Key Required |
|----------|---------------|-----------------|
| Gemini | `gemini-1.5-flash`, `gemini-1.5-pro` | ✅ Yes |
| OpenAI | `gpt-4o-mini`, `gpt-4o` | ✅ Yes |
| Anthropic | `claude-3-haiku-20240307` | ✅ Yes |
| Grok (xAI) | `grok-beta` | ✅ Yes |
| Ollama | `llama3`, `mistral`, `phi3` | ❌ No (local) |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/ingest` | Manual upload resumes, start ingestion |
| `POST` | `/api/zoho/ingest` | **Trigger full Zoho JD + Candidate pull** |
| `GET` | `/api/status/{job_id}` | Check ingestion/ranking status |
| `POST` | `/api/rank` | Start LLM ranking for a job |
| `GET` | `/api/results/{job_id}` | Get ranked candidate list |
| `GET` | `/api/results/{job_id}/{candidate_id}/docx` | Download branded DOCX |

**API Docs:** http://localhost:8000/docs

---

## Project Structure

```
/api/          — FastAPI app, schemas, middleware
/pipeline/     — Parse, chunk, embed, rank, LLM, DOCX
/providers/    — Swappable: embedding, vector store, 5 LLM clients
/prompts/      — assess_v1.txt (LLM system prompt)
/data/         — resumes/ and chroma/ (auto-created)
/tests/        — Unit + integration tests
app.py         — Streamlit UI
settings.py    — All config from .env
requirements.txt
```

---

## Running Tests

```bash
# All tests
pytest tests/ -v

# Specific test file
pytest tests/test_response_parser.py -v
pytest tests/test_metadata.py -v
```

---

## Key Design Decisions

- **SHA-256 dedup**: Re-uploading the same file is idempotent — ChromaDB doc ID = SHA-256 of file bytes
- **Zero LLM tokens in Phase 3**: Semantic search uses only local embeddings — cost-free ranking
- **One LLM call per candidate**: Never batched; ensures full context and isolated assessment
- **Retry with backoff**: Up to 3 retries on LLM failures, exponential backoff via `tenacity`
- **All providers swappable**: Selected at runtime from Streamlit sidebar, no hardcoded provider

---

## Detailed Code Documentation

### Root Files

- **`app.py`**: Streamlit UI for ATS RAG Pipeline.
  - Connects directly to FastAPI backend (`STREAMLIT_BACKEND_URL`). Provides 3 tabs: Upload & Ingest, Rank Candidates, Results. Contains CSS and UI logic.
  - `refresh_status()`: Polls the backend for ingestion/ranking job status.
  - `_tier_badge(tier: str)`: Returns HTML for tier badges.
  - `_rec_badge(rec: str)`: Returns HTML for recommendation badges.

- **`settings.py`**: All configuration loaded from environment / `.env` file.
  - `Settings`: Pydantic BaseSettings class holding configuration including Paths, Vector Store, Chunking, Retrieval, LLM defaults, and API Keys.
  - `get_settings()`: Returns a cached instance of `Settings`.

### API Module (`/api/`)

- **`main.py`**: FastAPI application entry point, including background tasks orchestration.
  - `on_startup()`: FastAPI startup event.
  - `_sha256(data: bytes)`: Helper to generate hashes.
  - `_run_ingestion(...)`: Background task for parse → chunk → embed → upsert.
  - `_run_zoho_orchestration(...)`: Background task to fetch JD/candidates from Zoho, trigger download and ingestion.
  - `_run_ranking(...)`: Background task to embed JD, run semantic search, and assess using LLMs.
  - `ingest_resumes(...)`: Endpoint `POST /api/ingest` for manual uploads.
  - `local_ingest_endpoint(...)`: Trigger ingestion for already present files.
  - `local_rank_endpoint(...)`: Trigger ranking using existing JD.
  - `job_status(...)`: Status check endpoint `GET /api/status/{job_id}`.
  - `rank_job(...)`: LLM ranking endpoint `POST /api/rank`.
  - `get_job_results(...)`: Results endpoint `GET /api/results/{job_id}`.
  - `get_candidate_module(...)`: Endpoint returning assessment JSON.
  - `download_candidate_docx(...)`: Endpoint to stream branded DOCX.

- **`middleware.py`**:
  - `RequestLoggingMiddleware.dispatch()`: Logs method, path, status, and duration for requests.

- **`schemas.py`**: Pydantic models.
  - Defined request and response models like `IngestResponse`, `JobStatusResponse`, `RankRequest`, `ResultsResponse`, `CandidateSummary`, `AssessmentModuleResponse`.

### Pipeline Module (`/pipeline/`)

- **`chunker.py`**: Text chunking via LangChain.
  - `chunk_text(text: str)`: Splits raw resume text into overlapping chunks.

- **`docx_renderer.py`**: Branded DOCX export.
  - Internal XML helpers for styled cells/margins/widths (`_set_cell_bg`, `_para_style`, `_heading_para`, `_body_para`).
  - `render_module(...)`: Builds complete branded A4 DOCX assessment report.

- **`embedder.py`**: Embedding wrapper.
  - `encode(texts: List[str])`: Encode a list of text strings.
  - `embed_single(text: str)`: Convenience wrapper for single text.

- **`llm_client.py`**: LLM factory and runner.
  - `get_llm_client(...)`: Runtime factory for concrete LLM clients.
  - `assess_candidate(...)`: Exponential backoff wrapper calling LLM to assess candidate against JD.

- **`metadata_extractor.py`**: spaCy-based metadata extraction.
  - `extract_email(text: str)`
  - `extract_phone(text: str)`
  - `calculate_years_of_experience(text: str)`: Sums non-overlapping date ranges in text.
  - `extract_metadata(text: str)`: Extracts email, phone, and total experience into dict.

- **`ranker.py`**: Phase 3 Semantic Search.
  - `embed_jd(jd_text: str)`: Returns JD embedding vector using the same local embedding model.
  - `get_top_k(...)`: Queries ChromaDB for most similar resumes.
  - `rank_candidates(...)`: Full semantic search pipeline.

- **`response_parser.py`**: LLM Output Validation.
  - Validators for LLM structural output (`_validate_scorecard`, `_validate_competency`, `_validate_interview_guide`).
  - `parse_and_validate(raw_response: str)`: Validates the output against schema.

- **`results_store.py`**: SQLite Database via SQLAlchemy.
  - Provides ORM models (`Job`, `Result`, `Error`).
  - `init_db()`, `get_db()`
  - Job helpers: `create_job()`, `get_job()`, `update_job_status()`, `increment_job_counters()`.
  - Result helpers: `save_result()`, `get_results()`, `get_result_module()`.
  - Error helpers: `log_error()`.

- **`resume_parser.py`**: Text extraction.
  - `get_ocr_reader()`: Lazy load EasyOCR.
  - `extract_text_ocr(path)`, `extract_text_pdf(path)`, `extract_text_docx(path)`
  - `extract_text(path)`: Auto-detects and extracts text from a PDF/DOCX.

- **`vector_store.py`**: Vector store facade.
  - `upsert_document(...)`
  - `query_top_k(...)`

### Providers Module (`/providers/`)

- **`base.py`**: Abstract Base Classes.
  - Defines `EmbeddingProvider`, `VectorStore`, `LLMClient` interfaces.

- **`embedding_local.py`**: Local embedded loaded as singleton.
  - `get_embedding_provider()`: Returns `LocalEmbeddingProvider` using `all-MiniLM-L6-v2`.

- **`llm_anthropic.py`**: Client for Anthropic.
  - `AnthropicClient.complete(...)`
- **`llm_gemini.py`**: Client for Google Gemini.
  - `GeminiClient.complete(...)`
- **`llm_grok.py`**: Client for xAI Grok.
  - `GrokClient.complete(...)`
- **`llm_ollama.py`**: Client for Local Ollama.
  - `OllamaClient.complete(...)`
- **`llm_openai.py`**: Client for OpenAI.
  - `OpenAIClient.complete(...)`

- **`vector_chroma.py`**: ChromaDB persistent store.
  - `ChromaVectorStore`: Implements `VectorStore` via `chromadb` persisting at `/data/chroma/`.
  - `get_vector_store()`: Singleton factory.

- **`zoho_auth.py`**: Zoho Authentication via `httpx`.
  - `ZohoAuth.get_token()` / `get_valid_zoho_token()`: Refreshes access token based on config.

- **`zoho_client.py`**: Zoho API Client.
  - `ZohoClient`: Abstraction over `https://recruit.zoho.*`.
    - `get_job_description(...)`: Fetches JD text.
    - `get_candidates_for_job(...)`: Lists candidate IDs.
    - `get_candidate_profile(...)`: Fetches custom field mapping.
    - `download_candidate_resume(...)`: Obtains resume attachment (PDF/DOCX).
    - `download_all_resumes_async(...)`: Batch parallel download.
    - Feedback loops (`update_candidate_fields(...)`, `update_application_status(...)`, `write_ats_score_to_zoho(...)`): To write assessment values back into the ATS system.

---

## ⚙️ How to Manipulate Pipeline Behavior

You can easily customize the behavior, strictness, and performance of the ATS pipeline by tweaking specific files and settings:

### 1. Adjusting the LLM Evaluation Prompt (Strictness & Criteria)
The entire logic of how candidates are assessed, scored, and tiered is controlled by the system prompt.
- **File:** `prompts/assess_v1.txt`
- **What to change:** Modify the prompt instructions to change the strictness of the grading, add specific mandatory skills, or alter the JSON output schema (if you also update the corresponding Pydantic schema in `api/schemas.py`).

### 2. Tuning the Retrieval Range (Top K)
By default, the semantic search phase selects the top 30 candidates to pass to the LLM. 
- **File:** `settings.py`
- **Variable:** `TOP_K = 30`
- **What to change:** Increase this number to evaluate more candidates with the LLM (costs more tokens/API calls), or decrease it for faster, cheaper runs.

### 3. Modifying Chunking Strategy
Resumes are split into chunks before being embedded into ChromaDB.
- **File:** `settings.py`
- **Variables:** `CHUNK_SIZE = 512`, `CHUNK_OVERLAP = 50`
- **What to change:** Adjust these if you find that the semantic search is missing context (larger chunks) or losing precision (smaller chunks).

### 4. Changing the Embedding Model
The local sentence transformer used for zero-cost semantic search.
- **File:** `settings.py`
- **Variable:** `EMBEDDING_MODEL = "all-MiniLM-L6-v2"`
- **What to change:** You can upgrade to a heavier model like `all-mpnet-base-v2` for better semantic matching accuracy at the cost of slight ingestion speed.

### 5. LLM Settings
While the Streamlit UI allows you to select the LLM and API keys, defaults can be hardcoded.
- **File:** `settings.py`
- **Variables:** `DEFAULT_LLM_PROVIDER`, `LLM_TEMPERATURE` (default `0.0` for consistency), `LLM_MAX_TOKENS`.
