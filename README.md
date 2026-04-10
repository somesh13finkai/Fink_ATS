# Finkraft Internal ATS RAG Pipeline

> **AI-powered resume ranking and candidate assessment system**
> Built for Finkraft internal recruiting — evaluates candidates against a JD in 4 phases: ingest → vectorize → semantic rank → LLM assessment.

---

## Architecture

```
Resumes (PDF/DOCX)
       ↓ Phase 1: Parse + Metadata Extract
       ↓ Phase 2: Chunk + Embed (local, all-MiniLM-L6-v2) → ChromaDB
JD Text
       ↓ Phase 3: Embed JD → Cosine Search → Top 30 (ZERO LLM tokens)
       ↓ Phase 4: LLM Assessment per candidate → JSON schema validation
               ↓
         SQLite (results) → FastAPI → Streamlit UI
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
# Edit .env — API keys are optional (can be entered in Streamlit sidebar at runtime)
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
| 1 | Select LLM provider, model, API key | Sidebar |
| 2 | Enter a Job ID (e.g. `senior-pm-apr2026`) | Tab 1 |
| 3 | Upload PDF/DOCX resumes (up to 1000) | Tab 1 |
| 4 | Click **Upload & Ingest Resumes** | Tab 1 |
| 5 | Monitor progress bar (polls every refresh) | Tab 1 |
| 6 | Paste full JD text | Tab 2 |
| 7 | Click **Run Ranking** | Tab 2 |
| 8 | Switch to Tab 3 → **Load Results** | Tab 3 |
| 9 | Expand candidates, view assessment, download DOCX | Tab 3 |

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
| `POST` | `/api/ingest` | Upload resumes, start ingestion |
| `GET` | `/api/status/{job_id}` | Check ingestion/ranking status |
| `POST` | `/api/rank` | Start LLM ranking for a job |
| `GET` | `/api/results/{job_id}` | Get ranked candidate list |
| `GET` | `/api/results/{job_id}/{candidate_id}/module` | Full assessment JSON |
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

## Zoho Recruit Integration (Phase 2 — Coming Soon)

The Zoho Recruit API layer (FR-17, FR-18, FR-19) is planned for Phase 2.
It will enable:
- Fetching candidates and resumes directly from Zoho
- Pushing ranked results (Poor / Good / Perfect buckets) back to Zoho
- Timeline: ~2 days of implementation once the pipeline is validated

Until then, use the Streamlit UI as the integration layer.
