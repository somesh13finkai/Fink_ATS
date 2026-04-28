"""
settings.py — All configuration loaded from environment / .env file.
No magic numbers anywhere else in the codebase.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path


class Settings(BaseSettings):
    # ── Paths ──────────────────────────────────────────────────────────────
    BASE_DIR: Path = Path(__file__).resolve().parent
    DATA_DIR: Path = BASE_DIR / "data"
    RESUMES_DIR: Path = DATA_DIR / "resumes"
    CHROMA_DIR: Path = DATA_DIR / "chroma"

    # ── Vector store ───────────────────────────────────────────────────────
    VECTOR_STORE_TYPE: str = "local"
    CHROMA_COLLECTION_PREFIX: str = "ats_resumes"

    # ── Chunking ───────────────────────────────────────────────────────────
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 50

    # ── Retrieval ──────────────────────────────────────────────────────────
    TOP_K: int = 30

    # ── LLM defaults (overridden at runtime from Streamlit sidebar) ────────
    DEFAULT_LLM_PROVIDER: str = "gemini"
    DEFAULT_LLM_MODEL: str = "gemini-1.5-flash"
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_TOKENS: int = 8192
    LLM_MAX_RETRIES: int = 3

    # ── API Server ─────────────────────────────────────────────────────────
    FASTAPI_HOST: str = "0.0.0.0"
    FASTAPI_PORT: int = 8000
    STREAMLIT_BACKEND_URL: str = "http://localhost:8000"

    # ── LLM API Keys (optional — can also be passed at runtime) ───────────
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GROK_API_KEY: str = ""

    # ── Google Vertex AI (fallback for Gemini if GEMINI_API_KEY is absent) ─
    GOOGLE_APPLICATION_CREDENTIALS: str = ""   # path to service-account .json
    VERTEX_PROJECT: str = ""                   # GCP project ID
    VERTEX_LOCATION: str = "us-central1"       # Vertex AI region

    # ── Zoho Recruit API ───────────────────────────────────────────────────
    ZOHO_CLIENT_ID: str = ""
    ZOHO_CLIENT_SECRET: str = ""
    ZOHO_REFRESH_TOKEN: str = ""
    ZOHO_DC: str = "in"

    # ── SQLite ─────────────────────────────────────────────────────────────
    SQLITE_DB_PATH: str = "data/ats.db"

    # ── Embedding model ────────────────────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
