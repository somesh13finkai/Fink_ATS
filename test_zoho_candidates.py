import httpx
from providers.zoho_auth import get_valid_zoho_token

# We will test the related list with specific pagination to see if Zoho 500s due to payload size
url = "https://recruit.zoho.com/recruit/v2/Job_Openings/509822000009650201/Candidates?per_page=5&page=1"
headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
resp = httpx.get(url, headers=headers)
print("STATUS CODE:", resp.status_code)
print("RESPONSE:", resp.text[:1000])
