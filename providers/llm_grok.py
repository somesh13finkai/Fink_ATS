"""
providers/llm_grok.py — xAI Grok LLM client (OpenAI-compatible API).
"""

import logging
from providers.base import LLMClient

logger = logging.getLogger(__name__)

GROK_BASE_URL = "https://api.x.ai/v1"


class GrokClient(LLMClient):
    """xAI Grok via OpenAI-compatible API endpoint."""

    def __init__(self, model: str, api_key: str):
        from openai import OpenAI
        self.model = model
        self._client = OpenAI(api_key=api_key, base_url=GROK_BASE_URL)

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content

    @property
    def provider_name(self) -> str:
        return "grok"
