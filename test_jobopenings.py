import httpx
from providers.zoho_auth import get_valid_zoho_token

def test():
    token = get_valid_zoho_token()
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}
    
    url = "https://recruit.zoho.com/recruit/v2/JobOpenings/509822000009650201/Candidates"
    try:
        resp = httpx.get(url, headers=headers)
        print("JobOpenings STATUS:", resp.status_code)
        print(resp.text[:500])
    except Exception as e:
        print("Error:", e)
        
if __name__ == '__main__':
    test()
