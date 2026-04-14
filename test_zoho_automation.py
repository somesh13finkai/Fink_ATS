import httpx
from providers.zoho_auth import get_valid_zoho_token

def test_automation():
    print("1. Fetching a candidate to test on...")
    token = get_valid_zoho_token()
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}
    
    # Get 1 random candidate securely
    resp = httpx.get("https://recruit.zoho.com/recruit/v2/Candidates?per_page=1", headers=headers)
    data = resp.json().get("data", [])
    if not data:
        print("No candidates found in the database!")
        return
        
    candidate_id = data[0]["id"]
    name = f"{data[0].get('First_Name', '')} {data[0].get('Last_Name', '')}"
    print(f"Target Acquired: [{candidate_id}] {name}")
    
    print("\n2. Testing Write Access: Injecting a Note into their profile...")
    notes_url = "https://recruit.zoho.com/recruit/v2/Notes"
    note_payload = {
        "data": [{
            "Parent_Id": candidate_id,
            "se_module": "Candidates",
            "Note_Title": "Fink_ATS API Verification",
            "Note_Content": "The AI integration successfully connected to this candidate! We officially have write-access."
        }]
    }
    note_resp = httpx.post(notes_url, headers=headers, json=note_payload)
    if note_resp.status_code in [200, 201]:
        print("✅ SUCCESS! Note injected perfectly. Check the candidate's profile in Zoho!")
    else:
        print(f"❌ FAILED to write Note: {note_resp.text}")

if __name__ == '__main__':
    test_automation()
