import httpx
import time
import logging
from typing import Optional
from settings import get_settings

logger = logging.getLogger(__name__)

class ZohoAuth:
    def __init__(self):
        self.settings = get_settings()
        self.access_token: Optional[str] = None
        self.expires_at: float = 0.0

    async def get_token(self) -> str:
        """Get a valid access token, refreshing if necessary (async)."""
        if not self.settings.ZOHO_CLIENT_ID or not self.settings.ZOHO_REFRESH_TOKEN:
            raise ValueError("ZOHO_CLIENT_ID or ZOHO_REFRESH_TOKEN not set in .env. Please configure them before using the Zoho Integration.")

        # If token is still perfectly valid (with 60 seconds of buffer)
        if self.access_token and time.time() < self.expires_at - 60:
            return self.access_token

        logger.info("Refreshing Zoho Recruit Access Token...")
        url = f"https://accounts.zoho.{self.settings.ZOHO_DC}/oauth/v2/token"
        params = {
            "refresh_token": self.settings.ZOHO_REFRESH_TOKEN,
            "client_id": self.settings.ZOHO_CLIENT_ID,
            "client_secret": self.settings.ZOHO_CLIENT_SECRET,
            "grant_type": "refresh_token"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, params=params, timeout=30.0)
            
        if response.status_code != 200:
            logger.error("Failed to refresh Zoho token. Did you whitelist the IP or use correct credentials?")
            raise Exception(f"Failed to refresh Zoho token: {response.text}")
            
        data = response.json()
        if "access_token" not in data:
            raise Exception(f"Invalid token response from Zoho: {data}")
            
        self.access_token = data["access_token"]
        expires_in = data.get("expires_in", 3600)
        self.expires_at = time.time() + int(expires_in)
        
        logger.info("Zoho Access Token refreshed successfully!")
        return self.access_token

# Singleton instance for the application lifecycle
_zoho_auth = ZohoAuth()

async def get_valid_zoho_token() -> str:
    """Helper method to inject into headers (async)."""
    return await _zoho_auth.get_token()
