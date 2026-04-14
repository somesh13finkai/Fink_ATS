import httpx
import json

print("\n--- Zoho Refresh Token Generator ---")
client_id = input("Enter your Client ID: ").strip()
client_secret = input("Enter your Client Secret: ").strip()
grant_token = input("Enter the temporary 'Grant Token' (Code): ").strip()
dc = input("Enter your Data Center (e.g. 'com', 'in', 'eu'): ").strip() or "com"

url = f"https://accounts.zoho.{dc}/oauth/v2/token"
params = {
    "grant_type": "authorization_code",
    "client_id": client_id,
    "client_secret": client_secret,
    "code": grant_token
}

print("\nExchanging...")
response = httpx.post(url, params=params)
data = response.json()

if "error" in data:
    print(f"\n❌ ERROR: {data['error']}")
    print("If it says 'invalid_code', your Grant Token expired (it only lasts a few minutes). Go generate a new one in the Zoho Console!")
else:
    print("\n✅ SUCCESS! Paste these into your .env file:")
    print("-" * 40)
    print(f"ZOHO_REFRESH_TOKEN={data.get('refresh_token')}")
    print(f"ZOHO_CLIENT_ID={client_id}")
    print(f"ZOHO_CLIENT_SECRET={client_secret}")
    print(f"ZOHO_DC={dc}")
    print("-" * 40)
