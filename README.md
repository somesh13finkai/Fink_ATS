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
