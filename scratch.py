import asyncio
from providers.zoho_client import ZohoClient

async def main():
    client = ZohoClient()
    profile = await client.get_candidate_profile("509822000009889558")
    import json
    print(json.dumps(profile, indent=2))

if __name__ == "__main__":
    asyncio.run(main())
