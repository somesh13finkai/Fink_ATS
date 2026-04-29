import httpx
import logging
import asyncio
from pathlib import Path
from typing import List, Dict, Optional, Any
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from providers.zoho_auth import get_valid_zoho_token
from settings import get_settings

logger = logging.getLogger(__name__)

# Zoho Recruit hiring pipeline stages (standard & custom values)
HIRING_STAGES = [
    "New",
    "Waiting-for-Evaluation",
    "Qualified",
    "Interview-to-be-Scheduled",
    "Screening",
    "Submission",
    "Offer",
    "Hired",
    "Rejected",
]

class ZohoClient:
    def __init__(self):
        self.settings = get_settings()
        self.base_url = f"https://recruit.zoho.{self.settings.ZOHO_DC}/recruit/v2"
        # We will manage the client externally or create one per method if needed, 
        # but for async, a persistent client is best.
        self._async_client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        self._async_client = httpx.AsyncClient(timeout=60.0)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._async_client:
            await self._async_client.aclose()

    def _get_client(self) -> httpx.AsyncClient:
        if self._async_client is None:
            # Fallback if not used as a context manager, though context manager is preferred
            self._async_client = httpx.AsyncClient(timeout=60.0)
        return self._async_client

    async def _headers(self) -> dict:
        token = await get_valid_zoho_token()
        return {
            "Authorization": f"Zoho-oauthtoken {token}",
            "Content-Type": "application/json"
        }

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError, httpx.ProtocolError)),
        before_sleep=lambda retry_state: logger.warning(
            f"Retrying Zoho request (attempt {retry_state.attempt_number}) due to {retry_state.outcome.exception()}..."
        )
    )
    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Helper to perform requests with retry logic."""
        headers = await self._headers()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))
        
        client = self._get_client()
        resp = await client.request(method, url, headers=headers, **kwargs)
        return resp

    # ── READ METHODS ──────────────────────────────────────────────────────────────

    async def get_job_description(self, job_id: str) -> Optional[str]:
        """Fetch the Job Description text for a Job Opening."""
        logger.info("ZohoClient: Fetching Job Opening ID %s", job_id)
        url = f"{self.base_url}/Job_Openings/{job_id}"
        resp = await self._request("GET", url)
        if resp.status_code != 200:
            logger.error("Failed to fetch job %s: %s", job_id, resp.text)
            return None
        data = resp.json()
        if "data" not in data or not data["data"]:
            return None
        return data["data"][0].get("Job_Description", "")

    async def get_candidates_for_job(self, job_id: str) -> List[Dict]:
        """Fetch all candidates associated with a Job Opening (paginated)."""
        logger.info("ZohoClient: Fetching associated candidates for Job %s", job_id)
        url = f"{self.base_url}/Job_Openings/{job_id}/associate"
        candidates = []
        page = 1
        while True:
            params = {"page": page, "per_page": 200}
            resp = await self._request("GET", url, params=params)
            if resp.status_code != 200:
                logger.error("Failed to fetch associated candidates: %s", resp.text)
                break
            data = resp.json()
            batch = data.get("data", [])
            candidates.extend(batch)
            
            # The /associate endpoint doesn't always reliably return info.more_records
            # The safest pagination check is whether the batch is smaller than per_page
            if len(batch) < 200:
                break
                
            page += 1
        logger.info("Fetched %d candidates for job %s", len(candidates), job_id)
        return candidates

    async def get_candidate_profile(self, candidate_id: str) -> Optional[Dict]:
        """
        Fetch the full candidate profile from Zoho Recruit.
        Returns a dict with all fields: name, email, phone, experience, skills, etc.
        """
        logger.info("ZohoClient: Fetching full profile for candidate %s", candidate_id)
        url = f"{self.base_url}/Candidates/{candidate_id}"
        resp = await self._request("GET", url)
        if resp.status_code != 200:
            logger.error("Failed to fetch candidate profile %s: %s", candidate_id, resp.text)
            return None
        data = resp.json()
        if "data" not in data or not data["data"]:
            logger.warning("No profile data returned for candidate %s", candidate_id)
            return None
        profile = data["data"][0]
        logger.info(
            "Fetched profile: %s %s <%s>",
            profile.get("First_Name", ""),
            profile.get("Last_Name", ""),
            profile.get("Email", ""),
        )
        return profile

    async def download_candidate_resume(self, candidate_id: str, job_id: str) -> Optional[tuple[Path, str]]:
        """
        Fetch the best resume attachment for a candidate and save to disk.
        Prefers PDF/DOCX files with 'resume' or 'cv' in the filename.
        Returns the (local Path, candidate_id) tuple.
        """
        att_url = f"{self.base_url}/Candidates/{candidate_id}/Attachments"
        list_resp = await self._request("GET", att_url)
        if list_resp.status_code != 200:
            logger.error("Failed to fetch attachment list for candidate %s", candidate_id)
            return None
        att_data = list_resp.json().get("data", [])
        if not att_data:
            logger.warning("No attachments found for candidate %s", candidate_id)
            return None

        # Prefer files that look like a resume over any arbitrary file
        RESUME_EXTS = {".pdf", ".docx", ".doc"}
        RESUME_KEYWORDS = {"resume", "cv"}

        def _score(att: Dict) -> int:
            raw_name = att.get("File_Name")
            name = (raw_name or "").lower()
            ext = Path(name).suffix
            score = 0
            if ext in RESUME_EXTS:
                score += 2
            if any(kw in name for kw in RESUME_KEYWORDS):
                score += 3
            return score

        target_att = max(att_data, key=_score)
        att_id = target_att["id"]
        filename = target_att.get("File_Name", f"resume_{candidate_id}.pdf")
        
        save_dir = self.settings.RESUMES_DIR / job_id
        save_dir.mkdir(parents=True, exist_ok=True)
        file_path = save_dir / filename

        # --- OPTIMIZATION: Skip if already exists ---
        if file_path.exists():
            logger.info("Skipping existing resume: %s", filename)
            return (file_path, candidate_id)

        dl_resp = await self._request("GET", f"{att_url}/{att_id}", follow_redirects=True)
        if dl_resp.status_code != 200:
            logger.error("Failed to download attachment %s", att_id)
            return None

        file_path.write_bytes(dl_resp.content)
        logger.info("Downloaded resume: %s", filename)
        return (file_path, candidate_id)

    async def download_all_resumes_async(self, candidates: List[Dict], job_id: str, concurrency: int = 10) -> List[tuple[Path, str]]:
        """
        Asynchronously download resumes for all candidates with controlled concurrency.
        Returns a list of (Path, candidate_id) tuples.
        """
        semaphore = asyncio.Semaphore(concurrency)
        saved_paths: List[tuple[Path, str]] = []
        
        async def _sem_download(cand_id: str):
            async with semaphore:
                return await self.download_candidate_resume(cand_id, job_id)
        
        tasks = []
        for cand in candidates:
            cand_id = cand.get("id")
            if cand_id:
                tasks.append(_sem_download(cand_id))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for res in results:
            if isinstance(res, tuple):
                saved_paths.append(res)
            elif isinstance(res, Exception):
                logger.error("Async download task failed: %s", res)
        
        return saved_paths

    # ── WRITE METHODS ─────────────────────────────────────────────────────────────

    async def update_candidate_fields(self, candidate_id: str, fields: Dict[str, Any]) -> bool:
        """
        Update arbitrary fields on a candidate's Zoho profile.
        """
        logger.info("ZohoClient: Updating candidate %s fields: %s", candidate_id, list(fields.keys()))
        url = f"{self.base_url}/Candidates/{candidate_id}"
        payload = {"data": [{**fields, "id": candidate_id}]}
        resp = await self._request("PUT", url, json=payload)
        if resp.status_code not in (200, 201):
            logger.error("Failed to update candidate %s: %s", candidate_id, resp.text)
            return False
        result = resp.json().get("data", [{}])[0]
        if result.get("code") == "SUCCESS":
            logger.info("Successfully updated candidate %s", candidate_id)
            return True
        logger.error("Update returned non-success: %s", result)
        return False

    async def update_application_status(
        self, job_id: str, candidate_id: str, stage: str
    ) -> bool:
        """
        Move a candidate to a different stage in the hiring pipeline for a Job Opening.
        """
        if stage not in HIRING_STAGES:
            logger.error(
                "Invalid stage '%s'. Must be one of: %s", stage, HIRING_STAGES
            )
            return False

        logger.info(
            "ZohoClient: Moving candidate %s → stage '%s' for job %s",
            candidate_id, stage, job_id,
        )
        url = f"{self.base_url}/Candidates/status"
        payload = {
            "data": [
                {
                    "ids": [candidate_id],
                    "jobids": [job_id],
                    "Candidate_Status": stage,
                }
            ]
        }
        resp = await self._request("PUT", url, json=payload)
        if resp.status_code not in (200, 201):
            logger.error(
                "Failed to update application status for candidate %s: %s",
                candidate_id, resp.text,
            )
            return False
        result = resp.json().get("data", [{}])[0]
        if result.get("code") == "SUCCESS":
            logger.info("Candidate %s moved to '%s'", candidate_id, stage)
            return True
        logger.error("Stage update returned non-success: %s", result)
        return False

    async def write_ats_score_to_zoho(
        self,
        candidate_id: str,
        overall_fit_score: float,
        profile_tier: str,
        recommendation: str = "",
    ) -> bool:
        """
        Push the ATS pipeline's AI assessment results back into the candidate's
        Zoho Recruit profile using custom fields.
        """
        logger.info(
            "ZohoClient: Writing ATS score (%.2f, %s) to candidate %s",
            overall_fit_score, profile_tier, candidate_id,
        )
        fields = {
            "ATS_Fit_Score": round(overall_fit_score, 2),
            "ATS_Profile_Tier": profile_tier,
            "ATS_Recommendation": recommendation,
        }
        return await self.update_candidate_fields(candidate_id, fields)
