import httpx
from providers.zoho_auth import get_valid_zoho_token
import json

url = "https://recruit.zoho.com/recruit/v2/Candidates?per_page=1"
headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
resp = httpx.get(url, headers=headers)
data = resp.json().get("data", [])
if data:
    keys = list(data[0].keys())
    print("ALL KEYS IN A CANDIDATE RECORD:")
    for k in keys:
        if "job" in k.lower() or "opening" in k.lower():
            print(f"--> {k} = {data[0][k]}")
        else:
            print(k)
else:
    print("NO DATA")
