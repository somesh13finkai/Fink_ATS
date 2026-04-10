"""
providers/llm_gemini.py — Google Gemini LLM client.
"""

import logging
from providers.base import LLMClient

logger = logging.getLogger(__name__)


class GeminiClient(LLMClient):
    """Google Gemini via google-generativeai SDK."""

    def __init__(self, model: str, api_key: str):
        import google.generativeai as genai
        self.model_name = model
        genai.configure(api_key=api_key)
        self._genai = genai
        self._model = genai.GenerativeModel(model)

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        import google.generativeai as genai
        full_prompt = f"{system_prompt}\n\n{user_message}"
        response = self._model.generate_content(
            full_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
            ),
        )
        return response.text

    @property
    def provider_name(self) -> str:
        return "gemini"
