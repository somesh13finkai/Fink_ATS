import httpx
from providers.zoho_auth import get_valid_zoho_token

def test():
    url = "https://recruit.zoho.com/recruit/v2/Applications?per_page=1"
    headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
    resp = httpx.get(url, headers=headers)
    print("STATUS:", resp.status_code)
    print(resp.text[:500])

if __name__ == '__main__':
    test()
