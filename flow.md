# Finkraft ATS: Zoho Recruit Pipeline Flow

This document details the end-to-end journey of a candidate from Zoho Recruit through the AI assessment pipeline and back into Zoho.

## 🔄 System Architecture

```mermaid
sequenceDiagram
    participant ZR as Zoho Recruit
    participant FA as Finkraft API
    participant VS as Vector Engine (ChromaDB)
    participant LLM as AI Models (Claude/Gemini)

    FA->>ZR: 1. Fetch JD & Candidates
    ZR-->>FA: Returns Metadata + Resumes
    FA->>FA: 2. Parse & Index
    FA->>VS: Store Embeddings + Zoho IDs
    
    Note over FA,VS: --- Ranking Phase ---
    
    FA->>VS: 3. Semantic Search (Top 30)
    VS-->>FA: Matches
    FA->>LLM: 4. AI Deep Assessment
    LLM-->>FA: Fit Score + Recommendation
    
    Note over FA,ZR: --- Write-back Phase ---
    
    FA->>ZR: 5. Push Fit Score & Tier
    FA->>ZR: 6. Move Top Candidate to "Interview"
```

---

## 🏗️ The 4-Phase Backend Flow

1.  **Zoho Ingestion Phase**:
    - The API calls the `/associate` endpoint to find all candidates linked to a specific Job ID.
    - It iterates through each candidate, identifies the best resume attachment (PDF/DOCX), and downloads it to `data/resumes/{job_id}/`.
    - **Mapping**: The system creates a mapping between the file on disk and the **Zoho Candidate ID**.

2.  **Semantic Ingestion**:
    - Resumes are converted to plain text.
    - **Metadata Extraction**: Contact info and years of experience are extracted.
    - **Vectorization**: Text is chunked (512 tokens) and converted into numbers (embeddings) via local `sentence-transformers`.
    - **Storage**: Vectors and original Zoho IDs are stored in **ChromaDB**.

3.  **The Ranking Engine**:
    - The Job Description is vectorized.
    - A cosine similarity search is performed to find the **Top 30** most relevant candidates (Zero-Cost phase).
    - These 30 candidates are sent to the **LLM (AI)** for a detailed fit analysis against the specific requirements.

4.  **The Write-back (Zoho Sync)**:
    - Results are saved to the local SQLite database.
    - The API then triggers the `ZohoClient` to:
        - Update **Custom Fields**: `ATS_Fit_Score`, `ATS_Profile_Tier`.
        - **Promote**: The highest-ranked candidate is automatically moved to the next stage (e.g., `Interview`) in your Zoho hiring pipeline.

---

## 🖼️ What it looks like in Zoho Recruit

Once the pipeline completes, here is what you will observe in your Zoho dashboard:

### 1. Candidate Record Updates
In the **Candidates** module, you will see three new pieces of data (provided custom fields are mapped):
- **ATS Fit Score**: e.g., `8.5`
- **ATS Profile Tier**: e.g., `Tier 1 – Strong Fit`
- **ATS Recommendation**: A summary of *why* the AI liked this candidate.

### 2. Hiring Pipeline Visuals
The candidate who scored the highest will physically move from the `Applied` column to the `Interview` (or `Screening`) column in the Kanban view.

### 3. Attachments
The resume we used for assessment will remain in the attachments, but the AI's "Branded DOCX" report can also be uploaded back if desired (feature ready for activation).

---

## 🛡️ Error & Edge Case Handling
- **Missing Resume**: If a candidate has no resume, the system logs it and moves to the next one without crashing.
- **Rate Limits**: The system sequentializes downloads and updates to avoid hitting Zoho's API rate limits.
- **Deduplication**: SHA-256 hashing ensures that if you re-run the ingestion, the system doesn't create duplicate vector entries for the same resume.
