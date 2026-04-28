"""
providers/llm_gemini.py — Google Gemini LLM client.

Auth priority (auto-detected at initialisation):
  1. Explicit api_key argument (passed from UI / test script)
  2. GEMINI_API_KEY in .env  → uses google-generativeai SDK
  3. GOOGLE_APPLICATION_CREDENTIALS + VERTEX_PROJECT in .env → uses Vertex AI SDK
  4. Application Default Credentials (gcloud auth) + VERTEX_PROJECT → Vertex AI
If none of the above are available an ImportError / ValueError is raised early.
"""

import logging
from providers.base import LLMClient

logger = logging.getLogger(__name__)


def _try_api_key(api_key: str) -> str | None:
    """Return a non-empty API key from the argument or .env, else None."""
    if api_key:
        return api_key
    try:
        from settings import get_settings
        key = get_settings().GEMINI_API_KEY
        return key if key else None
    except Exception:
        return None


def _try_vertex_creds() -> tuple[str | None, str, str]:
    """
    Return (credentials_path_or_None, project, location) from settings.
    credentials_path is None when we rely on ADC (gcloud auth / workload identity).
    """
    try:
        from settings import get_settings
        s = get_settings()
        return (
            s.GOOGLE_APPLICATION_CREDENTIALS or None,
            s.VERTEX_PROJECT,
            s.VERTEX_LOCATION or "us-central1",
        )
    except Exception:
        return None, "", "us-central1"


class GeminiClient(LLMClient):
    """
    Google Gemini via:
      • google-generativeai SDK  (API key path)
      • google-cloud-aiplatform  (Vertex AI path)

    Auto-selects the right backend at construction time.
    """

    def __init__(self, model: str, api_key: str = ""):
        self.model_name = model
        self._backend: str  # "genai" or "vertex"

        # ── Priority 1 & 2: API key ──────────────────────────────────────────
        resolved_key = _try_api_key(api_key)
        if resolved_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=resolved_key)
                self._genai = genai
                self._model_obj = genai.GenerativeModel(model)
                self._backend = "genai"
                logger.info("GeminiClient: using google-generativeai SDK (API key)")
                return
            except Exception as exc:
                logger.warning(
                    "GeminiClient: API key present but google-generativeai failed (%s). "
                    "Falling back to Vertex AI.", exc
                )

        # ── Priority 3 & 4: Vertex AI ────────────────────────────────────────
        creds_path, project, location = _try_vertex_creds()

        if not project:
            raise ValueError(
                "GeminiClient: No usable auth found. "
                "Set GEMINI_API_KEY *or* (VERTEX_PROJECT + GOOGLE_APPLICATION_CREDENTIALS) in .env"
            )

        try:
            import vertexai
            from vertexai.generative_models import GenerativeModel

            kwargs: dict = {"project": project, "location": location}
            if creds_path:
                from google.oauth2 import service_account
                creds = service_account.Credentials.from_service_account_file(
                    creds_path,
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
                kwargs["credentials"] = creds
                logger.info(
                    "GeminiClient: using Vertex AI with service-account JSON (%s)", creds_path
                )
            else:
                logger.info(
                    "GeminiClient: using Vertex AI with Application Default Credentials"
                )

            vertexai.init(**kwargs)
            self._vertex_model = GenerativeModel(model)
            self._backend = "vertex"

        except ImportError:
            raise ImportError(
                "google-cloud-aiplatform is not installed. "
                "Run: pip install google-cloud-aiplatform"
            )

    # ── Inference ────────────────────────────────────────────────────────────

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2000,
        temperature: float = 0.0,
    ) -> str:
        full_prompt = f"{system_prompt}\n\n{user_message}"

        if self._backend == "genai":
            import google.generativeai as genai
            response = self._model_obj.generate_content(
                full_prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            return response.text

        else:  # vertex
            from vertexai.generative_models import GenerationConfig
            response = self._vertex_model.generate_content(
                full_prompt,
                generation_config=GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            return response.text

    @property
    def provider_name(self) -> str:
        return "gemini"
