"""
test_all.py — Live smoke tests for zoho_client.py methods.
Uses the first real candidate from the job to test profile + write-back methods.
"""
import asyncio
from providers.zoho_client import ZohoClient

JOB_ID = "509822000009650201"

async def test():
    client = ZohoClient()

    print("1. get_job_description...")
    jd = await client.get_job_description(JOB_ID)
    print(f" -> {'WORKING' if jd else 'FAILED'} (len={len(str(jd))})\n")

    print("2. get_candidates_for_job...")
    cands = await client.get_candidates_for_job(JOB_ID)
    print(f" -> {'WORKING' if cands else 'FAILED'} ({len(cands)} candidates)\n")

    if not cands:
        print("No candidates to test further.")
        return

    # Pick the first candidate for profile + write-back tests
    first = cands[0]
    cid = first.get("id")
    print(f"   Using candidate ID: {cid} for remaining tests.\n")

    print("3. get_candidate_profile...")
    profile = await client.get_candidate_profile(cid)
    if profile:
        print(f" -> WORKING")
        print(f"    Name : {profile.get('First_Name')} {profile.get('Last_Name')}")
        print(f"    Email: {profile.get('Email')}")
        print(f"    Phone: {profile.get('Mobile')}")
        print(f"    Exp  : {profile.get('Experience_in_Years')} yrs")
    else:
        print(" -> FAILED\n")

    print("\n4. update_candidate_fields (non-destructive test — same values)...")
    current_employer = profile.get("Current_Employer", "") if profile else ""
    ok = await client.update_candidate_fields(cid, {"Current_Employer": current_employer})
    print(f" -> {'WORKING' if ok else 'FAILED (check logs)'}\n")

    print("5. write_ats_score_to_zoho (custom fields test)...")
    ok2 = await client.write_ats_score_to_zoho(
        candidate_id=cid,
        overall_fit_score=8.5,
        profile_tier="Tier 1 – Strong Fit",
        recommendation="Highly recommended for interview based on ATS pipeline assessment.",
    )
    print(f" -> {'WORKING' if ok2 else 'FAILED — likely needs custom fields in Zoho (ATS_Fit_Score, ATS_Profile_Tier, ATS_Recommendation)'}\n")

    print("6. update_application_status (moving to Screening)...")
    ok3 = await client.update_application_status(JOB_ID, cid, "Screening")
    print(f" -> {'WORKING' if ok3 else 'FAILED'}\n")

if __name__ == "__main__":
    asyncio.run(test())
