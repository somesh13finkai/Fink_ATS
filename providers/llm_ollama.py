"""
providers/llm_ollama.py — Ollama local LLM client.
"""

import logging
import httpx
from providers.base import LLMClient

logger = logging.getLogger(__name__)


class OllamaClient(LLMClient):
    """Calls a locally-running Ollama instance (http://localhost:11434)."""

    def __init__(self, model: str, api_key: str = "", base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url.rstrip("/")

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
            "stream": False,
        }
        response = httpx.post(url, json=payload, timeout=120)
        response.raise_for_status()
        data = response.json()
        return data["message"]["content"]

    @property
    def provider_name(self) -> str:
        return "ollama"
