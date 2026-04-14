import httpx
from providers.zoho_auth import get_valid_zoho_token

def test():
    headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
    url = "https://recruit.zoho.com/recruit/v2/Job_Openings/509822000009650201/Attachments"
    resp = httpx.get(url, headers=headers)
    print("STATUS:", resp.status_code)
    print("DATA:", resp.text[:1000])

if __name__ == '__main__':
    test()
