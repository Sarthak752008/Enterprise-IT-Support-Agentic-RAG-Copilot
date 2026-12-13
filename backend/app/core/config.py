"""Application configuration settings."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration loaded from environment variables."""

    app_name: str = "Enterprise IT Support Agentic RAG Copilot"
    app_env: str = "development"
    app_version: str = "0.5.0"
    api_v1_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"
    vector_store_backend: str = "chroma"
    chroma_persist_dir: str = "./data/chroma"
    pinecone_api_key: str = ""
    pinecone_index_name: str = "enterprise-it-copilot"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_backend: Literal["sentence_transformers", "fastembed", "hash"] = "sentence_transformers"
    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    cross_encoder_backend: Literal["sentence_transformers", "fastembed"] = "sentence_transformers"
    enable_cross_encoder: bool = True
    rrf_k: int = 60
    retrieval_candidate_pool: int = 10
    retrieval_top_k: int = 3
    groq_api_key: str = ""
    groq_fallback_model: str = ""
    groq_vision_model: str = ""
    groq_max_completion_tokens: int = 0
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.2:3b"
    ollama_vision_model: str = "moondream"
    llm_routing_mode: Literal["auto", "groq", "gemini", "ollama"] = "auto"
    llm_timeout_seconds: int = 30
    tavily_api_key: str = ""
    max_kb_rewrite_retries: int = 2
    upload_storage_backend: Literal["local", "database"] = "local"
    upload_storage_dir: str = "./data/uploads"
    max_upload_size_mb: int = 10
    chunk_size: int = 800
    chunk_overlap: int = 120

    # Database
    database_url: str = "sqlite:///./data/copilot.db"
    mongodb_uri: str = ""
    mongodb_db_name: str = "enterprise_it_copilot"

    # Security & JWT
    jwt_secret_key: str = "dev-only-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Registration & Cookies
    allow_employee_registration: bool = True
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    refresh_cookie_name: str = "copilot_refresh_token"
    csrf_cookie_name: str = "copilot_csrf_token"

    # Auth Rate Limiting
    auth_rate_limit_max_attempts: int = 10
    auth_rate_limit_window_seconds: int = 60

    # Bootstrap CLI & Admin Key
    admin_email: str = ""
    admin_password: str = ""
    admin_name: str = "System Administrator"
    admin_api_key: str = ""
    dev_quick_login_pin: str = "2026"
    default_org_name: str = "Enterprise IT Workspace"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url")
    @classmethod
    def use_postgres_driver(cls, value: str) -> str:
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return f"postgresql+psycopg://{value.removeprefix(prefix)}"
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    settings = Settings()
    if settings.app_env.lower() == "production":
        if (
            not settings.jwt_secret_key
            or settings.jwt_secret_key.startswith("dev-only-")
            or settings.jwt_secret_key.startswith("change-me-")
            or len(settings.jwt_secret_key) < 32
        ):
            raise RuntimeError(
                "Production startup blocked: JWT_SECRET_KEY must be set to a strong 32+ character secret."
            )
    return settings
