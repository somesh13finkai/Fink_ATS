"""
providers/llm_anthropic.py — Anthropic Claude LLM client.
"""

import logging
from providers.base import LLMClient

logger = logging.getLogger(__name__)


class AnthropicClient(LLMClient):
    """Anthropic Claude models via official anthropic SDK."""

    def __init__(self, model: str, api_key: str):
        import anthropic
        self.model = model
        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        # FORCE 8192 TO ENSURE NO TRUNCATION
        forced_tokens = 8192
        logger.info(f"Anthropic complete called with original max_tokens={max_tokens}, forcing to {forced_tokens}")
        message = self._client.messages.create(
            model=self.model,
            max_tokens=forced_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        return message.content[0].text

    @property
    def provider_name(self) -> str:
        return "anthropic"
