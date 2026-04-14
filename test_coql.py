import httpx
from providers.zoho_auth import get_valid_zoho_token

def test():
    url = "https://recruit.zoho.com/recruit/v2/coql"
    headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
    payload = {
        "select_query": "select Candidate_ID, First_Name, Last_Name from Candidates where Job_Opening_ID = '509822000009650201'"
    }
    resp = httpx.post(url, headers=headers, json=payload)
    print("STATUS:", resp.status_code)
    print(resp.text[:500])

if __name__ == '__main__':
    test()
