"""
test_e2e_zoho.py — Full end-to-end pipeline test.
Flow: Trigger Zoho Ingest -> Poll until Ingested -> Trigger Rank with Zoho Sync.
"""
import time
import httpx
import sys

BASE_URL = "http://localhost:8000"
JOB_ID = "509822000009695859"

def poll_status(job_id):
    print(f"⏳ Polling status for job {job_id}...")
    while True:
        resp = httpx.get(f"{BASE_URL}/api/status/{job_id}", timeout=60.0)
        data = resp.json()
        status = data.get("status")
        processed = data.get("processed")
        failed = data.get("failed")
        
        print(f"   Status: {status} | Processed: {processed} | Failed: {failed}")
        
        if status in ("done", "failed"):
            return status
        time.sleep(5)

def run_e2e():
    # 1. Trigger Zoho Ingest
    print("\n🚀 Step 1: Triggering Zoho Ingest...")
    ingest_resp = httpx.post(
        f"{BASE_URL}/api/zoho/ingest",
        json={"zoho_job_id": JOB_ID}
    )
    if ingest_resp.status_code != 200:
        print(f"❌ Ingest Trigger Failed: {ingest_resp.text}")
        return
    print("✅ Ingest Queued successfully.")

    # 2. Poll until ingestion is done
    status = poll_status(JOB_ID)
    if status == "failed":
        print("❌ Ingestion Failed. Check logs.")
        return
    
    # 3. Trigger Ranking with Zoho Sync
    print("\n🚀 Step 2: Triggering Ranking with zoho_sync=True...")
    # NOTE: You'll need an LLM API Key here. For this test, I'll assume it's in .env or passed.
    # We will use the JD we just downloaded during ingestion.
    try:
        from pipeline.results_store import SessionLocal # only works if run in same dir
        # We need the JD text for the rank call. Let's read the file we just downloaded.
        from settings import get_settings
        settings = get_settings()
        jd_path = settings.RESUMES_DIR / JOB_ID / "zoho_job_description.txt"
        jd_text = jd_path.read_text(encoding="utf-8")
    except Exception as e:
        print(f"❌ Could not read JD from disk: {e}")
        return

    provider = settings.DEFAULT_LLM_PROVIDER
    model = settings.DEFAULT_LLM_MODEL

    api_key_map = {
        "anthropic": settings.ANTHROPIC_API_KEY if settings.ANTHROPIC_API_KEY else "",
        "gemini": settings.GEMINI_API_KEY if settings.GEMINI_API_KEY else "",
        "openai": settings.OPENAI_API_KEY if settings.OPENAI_API_KEY else "",
        "grok": settings.GROK_API_KEY if settings.GROK_API_KEY else "",
    }
    
    api_key = api_key_map.get(provider, "")

    rank_resp = httpx.post(
        f"{BASE_URL}/api/rank",
        json={
            "job_id": JOB_ID,
            "jd_text": jd_text,
            "provider": provider,
            "model": model,
            "api_key": api_key,
            "zoho_sync": True
        }
    )
    if rank_resp.status_code != 200:
        print(f"❌ Ranking Trigger Failed: {rank_resp.text}")
        return
    print("✅ Ranking Started with Zoho Sync enabled.")

    # 4. Poll until ranking is done
    status = poll_status(JOB_ID)
    if status == "done":
        print("\n🏆 FINISHED! Check the logs for 'Zoho Sync success' messages.")
    else:
        print("\n❌ Ranking Failed.")

if __name__ == "__main__":
    run_e2e()
