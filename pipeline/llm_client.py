"""
pipeline/llm_client.py — Phase 4: LLM factory + retry-wrapped assessment runner.

get_llm_client(provider, model, api_key) → LLMClient
assess_candidate(llm, resume_text, jd_text, system_prompt) → str (raw JSON)
"""

import logging
import time
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from providers.base import LLMClient
from settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()

# ── Factory ────────────────────────────────────────────────────────────────────

def get_llm_client(provider: str, model: str, api_key: str = "") -> LLMClient:
    """
    Runtime factory: resolve provider string → concrete LLMClient.

    Args:
        provider: One of: ollama, gemini, openai, anthropic, grok (case-insensitive).
        model:    Model name string (e.g. "gemini-1.5-flash", "gpt-4o-mini").
        api_key:  API key (not required for Ollama).

    Returns:
        Configured LLMClient instance.

    Raises:
        ValueError: If provider is unknown.
    """
    p = provider.lower().strip()

    if p == "ollama":
        from providers.llm_ollama import OllamaClient
        return OllamaClient(model=model, api_key=api_key)
    elif p == "gemini":
        from providers.llm_gemini import GeminiClient
        return GeminiClient(model=model, api_key=api_key)
    elif p == "openai":
        from providers.llm_openai import OpenAIClient
        return OpenAIClient(model=model, api_key=api_key)
    elif p == "anthropic":
        from providers.llm_anthropic import AnthropicClient
        return AnthropicClient(model=model, api_key=api_key)
    elif p == "grok":
        from providers.llm_grok import GrokClient
        return GrokClient(model=model, api_key=api_key)
    else:
        raise ValueError(
            f"Unknown LLM provider: '{provider}'. "
            "Choose from: ollama, gemini, openai, anthropic, grok"
        )


# ── Retry-wrapped assessment call ──────────────────────────────────────────────

@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(_settings.LLM_MAX_RETRIES),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True,
)
def _call_with_retry(
    llm: LLMClient,
    system_prompt: str,
    user_message: str,
    max_tokens: int,
    temperature: float,
) -> str:
    return llm.complete(
        system_prompt=system_prompt,
        user_message=user_message,
        max_tokens=max_tokens,
        temperature=temperature,
    )


def assess_candidate(
    llm: LLMClient,
    resume_text: str,
    jd_text: str,
    system_prompt: str,
) -> Optional[str]:
    """
    Call the LLM to assess ONE candidate against the JD.

    - One isolated call per candidate (never batched).
    - Exponential backoff, max 3 retries.
    - Returns raw JSON string, or None on ultimate failure.

    Args:
        llm:           Configured LLMClient instance.
        resume_text:   Full resume text for this candidate.
        jd_text:       Full job description text.
        system_prompt: Assessment system prompt from assess_v1.txt.

    Returns:
        Raw JSON string from LLM, or None on failure.
    """
    user_message = (
        f"## JOB DESCRIPTION\n\n{jd_text}\n\n"
        f"## CANDIDATE RESUME\n\n{resume_text}"
    )
    try:
        raw = _call_with_retry(
            llm=llm,
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=_settings.LLM_MAX_TOKENS,
            temperature=_settings.LLM_TEMPERATURE,
        )
        return raw
    except Exception as exc:
        logger.error("LLM assessment failed after retries: %s", exc)
        return None
