"""
ExportConnect AI Engine — Unified Configuration via pydantic-settings.
All values sourced from environment variables / .env file.
No hardcoded values permitted.
"""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(Exception):
    """Raised when a required configuration key is missing or invalid."""
    pass


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    # ── Database ───────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite+aiosqlite:///./catalogue.db"

    # ── Redis ──────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── Security ───────────────────────────────────────────────────────────
    SECRET_KEY: str = ""  # Required in production — validated below

    # ── Storage ────────────────────────────────────────────────────────────
    UPLOAD_DIR: str = str((Path(__file__).parent / "uploads").resolve())
    OUTPUT_DIR: str = str((Path(__file__).parent / "outputs").resolve())
    MAX_FILE_SIZE_MB: int = 20
    ALLOWED_IMAGE_EXTENSIONS: str = "jpg,jpeg,png,webp"
    ALLOWED_CERT_EXTENSIONS: str = "pdf"

    # ── App ────────────────────────────────────────────────────────────────
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    STRICT_VALIDATION_MODE: bool = False
    CELERY_WORKER_CONCURRENCY: int = 4

    # ── AI APIs: Catalogue + Translation (modules/catalogue, modules/nlp) ──
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash-lite"  # fixed from gemini-2.0-flash
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    MISTRAL_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    USE_PAID_API: bool = False
    PAID_API_KEY: str = ""
    PAID_API_PROVIDER: str = "mistral"  # "mistral", "anthropic", "openai"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "mistral"

    # ── AI APIs: Vision / Extraction (modules/vision) ─────────────────────
    # Separate Gemini key so OCR quota is isolated from translation quota.
    GEMINI_OCR_API_KEY: str = ""  # formerly in pipeline/.env
    GEMINI_OCR_MODEL: str = "gemini-2.0-flash-lite"  # fixed from gemini-3.1-flash-lite-preview
    OCR_API_KEY: str = ""  # OCR.Space API key — formerly in pipeline/.env

    # ── Encryption ────────────────────────────────────────────────────────
    FERNET_KEY: str = ""  # Optional in dev; required in production

    # ── Internal API Access ───────────────────────────────────────────────
    INTERNAL_ACCESS_KEY: str = ""

    # ── RAG / Knowledge Base ──────────────────────────────────────────────
    VECTOR_DB_BACKEND: str = "chromadb"
    CHROMA_PERSIST_DIR: str = "./knowledge_base/chroma_db"
    EMBEDDING_BACKEND: str = "sentence_transformers"
    EMBEDDING_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    INGESTION_LOG_PATH: str = "logs/ingestion_log.jsonl"

    # ── Token Budget Management (Item 1) ──────────────────────────────────
    TOKEN_BUDGET_CONTEXT_MAX: int = 3000        # max tokens for retrieved context block
    TOKEN_BUDGET_PRODUCT_JSON_MAX: int = 800    # max tokens for product data
    TOKEN_BUDGET_SYSTEM_PROMPT_MAX: int = 400   # max tokens for system prompt
    TOKEN_BUDGET_GENERATION_RESERVE: int = 1200 # reserved for LLM output
    TOKEN_BUDGET_SAFETY_MARGIN: int = 200       # buffer

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_must_be_set(cls, v: str) -> str:
        if not v:
            raise ValueError(
                "SECRET_KEY is required. Set it in your .env file."
            )
        return v

    @property
    def allowed_image_ext_list(self) -> list[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_IMAGE_EXTENSIONS.split(",")]

    @property
    def allowed_cert_ext_list(self) -> list[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_CERT_EXTENSIONS.split(",")]

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024


def get_settings() -> Settings:
    """
    Instantiate and validate settings.
    Raises ConfigurationError with a clear message if required keys are missing.
    """
    try:
        return Settings()
    except Exception as exc:
        missing = []
        error_str = str(exc)
        if "SECRET_KEY" in error_str:
            missing.append("SECRET_KEY")
        if missing:
            raise ConfigurationError(
                f"Missing required configuration variable(s): {', '.join(missing)}. "
                f"Set them in your .env file or as environment variables."
            ) from exc
        raise ConfigurationError(
            f"Configuration error: {exc}"
        ) from exc
