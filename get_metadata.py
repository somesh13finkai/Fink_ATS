import httpx
from providers.zoho_auth import get_valid_zoho_token
url = "https://recruit.zoho.com/recruit/v2/Candidates?per_page=1"
headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
print(httpx.get(url, headers=headers).text)
