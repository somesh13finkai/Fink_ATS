"""
settings.py — All configuration loaded from environment / .env file.
No magic numbers anywhere else in the codebase.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path


class Settings(BaseSettings):
    # ── Paths ──────────────────────────────────────────────────────────────
    # The root directory of the project.
    BASE_DIR: Path = Path(__file__).resolve().parent
    # Directory where all persistent data (DBs, resumes) is stored.
    DATA_DIR: Path = BASE_DIR / "data"
    # Sub-directory where uploaded/downloaded resumes are saved as physical files.
    RESUMES_DIR: Path = DATA_DIR / "resumes"
    # Directory where the Chroma vector database stores its index.
    CHROMA_DIR: Path = DATA_DIR / "chroma"

    # ── Vector store ───────────────────────────────────────────────────────
    # Type of vector storage. Currently defaults to "local" (ChromaDB).
    VECTOR_STORE_TYPE: str = "local"
    # The prefix for Chroma collection names (one collection is created per Job ID).
    CHROMA_COLLECTION_PREFIX: str = "ats_resumes"

    # ── Chunking ───────────────────────────────────────────────────────────
    # Character limit for each text segment. 
    # IMPACT: Smaller values (e.g. 256) make search more precise for specific keywords but may lose context. 
    # Larger values (e.g. 1024) provide more context to the embedding model but may pull in irrelevant text.
    CHUNK_SIZE: int = 512
    # Number of characters to repeat from the previous chunk.
    # IMPACT: Higher overlap (e.g. 100) ensures sentences split across chunks are preserved but increases DB size 
    # and search time. Lower overlap is faster but might cut off important context at chunk boundaries.
    CHUNK_OVERLAP: int = 50

    # ── Retrieval ──────────────────────────────────────────────────────────
    # The number of "top matching" candidates to retrieve for AI assessment.
    # IMPACT: Increasing this (e.g. to 50 or 100) improves "Recall" (finding more potentially good candidates),
    # but linearly increases your AI API costs and the time it takes to complete a ranking job.
    TOP_K: int = 30

    # ── LLM defaults (overridden at runtime from Streamlit sidebar) ────────
    # The default AI service to use (e.g., 'gemini', 'anthropic', 'openai', 'grok').
    DEFAULT_LLM_PROVIDER: str = "gemini"
    # The specific AI model version. Note: Ensure the provider matches the model name.
    DEFAULT_LLM_MODEL: str = "gemini-2.5-flash"
    # Controls "creativity" (0.0 = deterministic/strict, 1.0 = creative). ATS uses 0.0 for factual accuracy.
    LLM_TEMPERATURE: float = 0.0
    # Maximum length of the AI's response in tokens. Prevents runaway costs or cut-off responses.
    LLM_MAX_TOKENS: int = 8192
    # Number of times to retry a request if the AI provider's API fails or times out.
    LLM_MAX_RETRIES: int = 3

    # ── API Server ─────────────────────────────────────────────────────────
    # Network address for the FastAPI server. Use '0.0.0.0' to allow external access.
    FASTAPI_HOST: str = "0.0.0.0"
    # Port on which the FastAPI backend runs.
    FASTAPI_PORT: int = 8000
    # The URL used by the Streamlit frontend to communicate with the FastAPI backend.
    STREAMLIT_BACKEND_URL: str = "http://localhost:8000"

    # ── LLM API Keys (optional — can also be passed at runtime) ───────────
    # API Keys for the various providers. Usually loaded from the .env file.
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GROK_API_KEY: str = ""

    # ── Google Vertex AI (fallback for Gemini if GEMINI_API_KEY is absent) ─
    # Path to the Google Cloud service account JSON file.
    GOOGLE_APPLICATION_CREDENTIALS: str = ""
    # Your Google Cloud Project ID.
    VERTEX_PROJECT: str = ""
    # The region for Vertex AI processing (e.g., 'us-central1' or 'asia-south1').
    VERTEX_LOCATION: str = "us-central1"

    # ── Zoho Recruit API ───────────────────────────────────────────────────
    # OAuth credentials obtained from the Zoho API Console (api-console.zoho.in).
    ZOHO_CLIENT_ID: str = ""
    ZOHO_CLIENT_SECRET: str = ""
    # The long-lived token used to generate temporary access tokens.
    ZOHO_REFRESH_TOKEN: str = ""
    # Data Center region: 'com' (US), 'in' (India), 'eu' (Europe).
    ZOHO_DC: str = "in"

    # ── SQLite ─────────────────────────────────────────────────────────────
    # Path to the internal database that tracks Job IDs, statuses, and AI results.
    SQLITE_DB_PATH: str = "data/ats.db"

    # ── Embedding model ────────────────────────────────────────────────────
    # The model used to turn text into numbers for semantic search.
    # IMPACT: This is the "brain" of the initial search. Higher quality models find better matches 
    # but may be slower. CRITICAL: If you change this, you must delete the 'data/chroma' folder 
    # and re-ingest all resumes, as old embeddings will be incompatible.
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
