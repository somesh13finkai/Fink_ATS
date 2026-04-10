# Bulk Testing the ATS Pipeline Locally

If you need to test the pipeline on several thousand resumes locally (without the Zoho Recruit API context), you should bypass the FastAPI layer (which could crash trying to handle a multipart form upload with 5,000 files) and run the ingestion and ranking functions directly using a Python script.

Here is the step-by-step strategy for doing this effectively:

### 1. Prepare your Local Data Directory
Create a folder locally (e.g., `bulk_resumes/`) and place all your PDF and DOCX files there. You can organize them into subfolders if you prefer.

### 2. Standalone Batch Processing Script
Create a script (e.g., `bulk_tester.py` at the root of the project). This script imports the `_run_ingestion` logic directly from your `api.main` file, bypassing HTTP completely. It batches the file paths (e.g., into chunks of 100) to keep memory usage low while maximizing throughput.

```python
# bulk_tester.py
import sys
from pathlib import Path
from pipeline.results_store import init_db, SessionLocal, create_job
from api.main import _run_ingestion

def bulk_test_ingestion(job_id: str, source_directory: str, batch_size: int = 100):
    # Initialize the local SQLite DB
    init_db()
    
    source_path = Path(source_directory)
    if not source_path.exists():
        print(f"Directory {source_directory} does not exist.")
        sys.exit(1)

    # Gather all PDFs and DOCX files recursively
    files = list(source_path.rglob("*.pdf")) + list(source_path.rglob("*.docx"))
    total_files = len(files)
    
    if total_files == 0:
        print("No resumes found.")
        sys.exit(0)
        
    print(f"Found {total_files} resumes. Starting batch ingestion for job ID: {job_id}")

    # Register the Job in the SQL DB
    db = SessionLocal()
    create_job(job_id=job_id, total_files=total_files, db=db)
    db.close()

    # Process files in batches to keep memory usage stable
    for i in range(0, total_files, batch_size):
        batch = files[i:i + batch_size]
        print(f"Processing batch {i//batch_size + 1}/{total_files // batch_size + 1} ({len(batch)} files)...")
        
        # This calls the exact same background logic as your API endpoint
        _run_ingestion(job_id=job_id, file_paths=batch)

    print(f"✅ Ingestion complete for {total_files} resumes!")
    print(f"Check the DB and Chroma for the results, or run the Ranking API endpoint.")

if __name__ == "__main__":
    # Example usage:
    # python bulk_tester.py test-job-001 /path/to/my/5000_resumes
    if len(sys.argv) < 3:
        print("Usage: python bulk_tester.py <job_id> <source_directory>")
        sys.exit(1)
        
    bulk_test_ingestion(job_id=sys.argv[1], source_directory=sys.argv[2])
```

### 3. Execution
1. Ensure your `.env` file is set up correctly for Gemini and Chroma.
2. Run the script:
   ```bash
   python bulk_tester.py bulk-test-01 ./my_thousands_of_resumes/
   ```
3. Since your `_run_ingestion` uses a try-except block, any corrupt PDFs or unparsable files will be gracefully skipped and safely logged to the local SQLite DB under `Error` and marked as `failed` inside the `Job` row.

### 4. Running the Ranking / Assessment
Once the ingestion finishes, you can test the semantic search and LLM module generation by hitting your local API via cURL or Postman, specifically pointing to the `job_id` you defined in the bulk test (`bulk-test-01`).

```bash
# Example ranking call
curl -X POST "http://localhost:8000/api/rank" \
  -H "Content-Type: application/json" \
  -d '{
    "job_id": "bulk-test-01",
    "jd_text": "We need a Senior Python Developer with 5 years experience in FastAPI and GenAI...",
    "provider": "gemini",
    "model": "gemini-1.5-pro-latest",
    "api_key": "YOUR_GEMINI_API_KEY"
}'
```

Because semantic search only pulls the "Top 30" (or however `pipeline.ranker` is configured), ranking will be extremely fast and you won't incur LLM costs for all 5,000 resumes, only the best semantic matches!
