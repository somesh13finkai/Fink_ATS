import httpx
from providers.zoho_auth import get_valid_zoho_token
import json

def test():
    url = "https://recruit.zoho.com/recruit/v2/settings/fields?module=Candidates"
    headers = {"Authorization": f"Zoho-oauthtoken {get_valid_zoho_token()}"}
    resp = httpx.get(url, headers=headers)
    print("STATUS:", resp.status_code)
    try:
        data = resp.json().get("fields", [])
        for f in data:
            if "job" in f.get("field_label", "").lower() or "job" in f.get("api_name", "").lower():
                print(f"Name: {f.get('api_name')} | Label: {f.get('field_label')} | Type: {f.get('data_type')}")
    except Exception as e:
        print(resp.text[:500])

if __name__ == '__main__':
    test()
