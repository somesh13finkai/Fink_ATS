import httpx
from providers.zoho_client import ZohoClient

def check():
    client = ZohoClient()
    
    print("=== MODULES ===")
    url = f"{client.base_url}/settings/modules"
    resp = httpx.get(url, headers=client._headers())
    if resp.status_code == 200:
        modules = resp.json().get("modules", [])
        for m in modules:
            name = m.get('api_name')
            if name and ('candidate' in name.lower() or 'job' in name.lower() or 'assoc' in name.lower() or 'appl' in name.lower()):
                print(f" Module found: {name}")
    else:
        print("Modules fetch failed:", resp.text)
        
    print("\n=== RELATED LISTS FOR JOB OPENINGS ===")
    rl_url = f"{client.base_url}/settings/related_lists?module=Job_Openings"
    resp4 = httpx.get(rl_url, headers=client._headers())
    if resp4.status_code == 200:
        rls = resp4.json().get("related_lists", [])
        for r in rls:
            print(f" Related List: {r.get('api_name')} | label: {r.get('display_label')}")
    else:
        print("Related Lists fetch failed:", resp4.status_code, resp4.text)

    print("\n=== Candidate Fields ===")
    f_url2 = f"{client.base_url}/settings/fields?module=Candidates"
    resp3 = httpx.get(f_url2, headers=client._headers())
    if resp3.status_code == 200:
        fields = resp3.json().get("fields", [])
        for f in fields:
            name = f.get('api_name')
            if name and ('job' in name.lower() or 'open' in name.lower()):
                print(f" Field in Candidates: {name}")

if __name__ == '__main__':
    check()
