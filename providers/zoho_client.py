import httpx
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from providers.zoho_auth import get_valid_zoho_token
from settings import get_settings

logger = logging.getLogger(__name__)

# Zoho Recruit hiring pipeline stages (standard values)
HIRING_STAGES = [
    "New",
    "Screening",
    "Submission",
    "Interview",
    "Offer",
    "Hired",
    "Rejected",
]

class ZohoClient:
    def __init__(self):
        self.settings = get_settings()
        self.base_url = f"https://recruit.zoho.{self.settings.ZOHO_DC}/recruit/v2"

    def _headers(self) -> dict:
        token = get_valid_zoho_token()
        return {
            "Authorization": f"Zoho-oauthtoken {token}",
            "Content-Type": "application/json"
        }

    # ── READ METHODS ──────────────────────────────────────────────────────────────

    def get_job_description(self, job_id: str) -> Optional[str]:
        """Fetch the Job Description text for a Job Opening."""
        logger.info("ZohoClient: Fetching Job Opening ID %s", job_id)
        url = f"{self.base_url}/Job_Openings/{job_id}"
        resp = httpx.get(url, headers=self._headers())
        if resp.status_code != 200:
            logger.error("Failed to fetch job %s: %s", job_id, resp.text)
            return None
        data = resp.json()
        if "data" not in data or not data["data"]:
            return None
        return data["data"][0].get("Job_Description", "")

    def get_candidates_for_job(self, job_id: str) -> List[Dict]:
        """Fetch all candidates associated with a Job Opening (paginated)."""
        logger.info("ZohoClient: Fetching associated candidates for Job %s", job_id)
        url = f"{self.base_url}/Job_Openings/{job_id}/associate"
        candidates = []
        page = 1
        while True:
            params = {"page": page, "per_page": 200}
            resp = httpx.get(url, headers=self._headers(), params=params)
            if resp.status_code != 200:
                logger.error("Failed to fetch associated candidates: %s", resp.text)
                break
            data = resp.json()
            batch = data.get("data", [])
            candidates.extend(batch)
            if not data.get("info", {}).get("more_records"):
                break
            page += 1
        logger.info("Fetched %d candidates for job %s", len(candidates), job_id)
        return candidates

    def get_candidate_profile(self, candidate_id: str) -> Optional[Dict]:
        """
        Fetch the full candidate profile from Zoho Recruit.
        Returns a dict with all fields: name, email, phone, experience, skills, etc.
        """
        logger.info("ZohoClient: Fetching full profile for candidate %s", candidate_id)
        url = f"{self.base_url}/Candidates/{candidate_id}"
        resp = httpx.get(url, headers=self._headers())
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

    def download_candidate_resume(self, candidate_id: str, job_id: str) -> Optional[Path]:
        """
        Fetch the best resume attachment for a candidate and save to disk.
        Prefers PDF/DOCX files with 'resume' or 'cv' in the filename.
        Returns the local Path to the saved file.
        """
        att_url = f"{self.base_url}/Candidates/{candidate_id}/Attachments"
        list_resp = httpx.get(att_url, headers=self._headers())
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
            name = att.get("File_Name", "").lower()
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

        dl_resp = httpx.get(f"{att_url}/{att_id}", headers=self._headers(), follow_redirects=True)
        if dl_resp.status_code != 200:
            logger.error("Failed to download attachment %s", att_id)
            return None

        save_dir = self.settings.RESUMES_DIR / job_id
        save_dir.mkdir(parents=True, exist_ok=True)
        file_path = save_dir / filename
        file_path.write_bytes(dl_resp.content)
        logger.info("Downloaded resume: %s", filename)
        return file_path

    # ── WRITE METHODS ─────────────────────────────────────────────────────────────

    def update_candidate_fields(self, candidate_id: str, fields: Dict[str, Any]) -> bool:
        """
        Update arbitrary fields on a candidate's Zoho profile.

        Args:
            candidate_id: The Zoho Candidate ID.
            fields: Dict of Zoho API field names to new values.
                    e.g. {"Current_Employer": "Finkraft", "Skill_Set": "Python, ML"}

        Returns:
            True if update succeeded, False otherwise.
        """
        logger.info("ZohoClient: Updating candidate %s fields: %s", candidate_id, list(fields.keys()))
        url = f"{self.base_url}/Candidates/{candidate_id}"
        payload = {"data": [{**fields, "id": candidate_id}]}
        resp = httpx.put(url, headers=self._headers(), json=payload)
        if resp.status_code not in (200, 201):
            logger.error("Failed to update candidate %s: %s", candidate_id, resp.text)
            return False
        result = resp.json().get("data", [{}])[0]
        if result.get("code") == "SUCCESS":
            logger.info("Successfully updated candidate %s", candidate_id)
            return True
        logger.error("Update returned non-success: %s", result)
        return False

    def update_application_status(
        self, job_id: str, candidate_id: str, stage: str
    ) -> bool:
        """
        Move a candidate to a different stage in the hiring pipeline for a Job Opening.

        Valid stages: New, Screening, Submission, Interview, Offer, Hired, Rejected

        Args:
            job_id: The Zoho Job Opening ID.
            candidate_id: The Zoho Candidate ID.
            stage: One of HIRING_STAGES.

        Returns:
            True if the update was accepted, False otherwise.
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
        resp = httpx.put(url, headers=self._headers(), json=payload)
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

    def write_ats_score_to_zoho(
        self,
        candidate_id: str,
        overall_fit_score: float,
        profile_tier: str,
        recommendation: str = "",
    ) -> bool:
        """
        Push the ATS pipeline's AI assessment results back into the candidate's
        Zoho Recruit profile using custom fields.

        Requires these custom fields to be created in your Zoho Recruit account:
          - ATS_Fit_Score  (Number / Decimal)
          - ATS_Profile_Tier  (Single-line text)
          - ATS_Recommendation  (Multi-line text)

        Args:
            candidate_id: The Zoho Candidate ID.
            overall_fit_score: Float score from 0–10 from our ranker.
            profile_tier: e.g. "Tier 1 – Strong Fit"
            recommendation: Short LLM-generated recommendation string.

        Returns:
            True if successful, False otherwise.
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
        return self.update_candidate_fields(candidate_id, fields)
