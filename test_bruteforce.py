import httpx
from providers.zoho_auth import get_valid_zoho_token

def test():
    names = [
        "Candidates", "Candidate", "Applicants", "Applications", 
        "Associates", "Job_Opening_Candidates", "JobOpenings_Candidates", 
        "associate_Candidates", "Associated_Candidates", "Job_Opening"
    ]
    
    headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
    
    for name in names:
        url = f"https://recruit.zoho.com/recruit/v2/Job_Openings/509822000009650201/{name}"
        try:
            resp = httpx.get(url, headers=headers)
            print(f"Testing {name}: {resp.status_code}")
            if resp.status_code == 200:
                print("SUCCESS:", resp.text[:200])
        except Exception as e:
            print(f"Testing {name} Failed: {e}")

if __name__ == '__main__':
    test()
