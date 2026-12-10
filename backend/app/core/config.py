"""Application configuration settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized configuration for SMARTGUARD AI."""

    app_name: str = "SMARTGUARD AI"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "smartguard-dev-secret-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 720

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'smartguard_ai.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    max_upload_size_mb: int = 25
    upload_dir: Path = BACKEND_DIR / "storage" / "uploads"
    models_dir: Path = ROOT_DIR / "models"
    datasets_dir: Path = ROOT_DIR / "datasets"
    documents_dir: Path = ROOT_DIR / "documents"

    llm_provider: str = "fallback"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    device_ingest_shared_secret: str = "dev-esp32-secret-change-me"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.models_dir.mkdir(parents=True, exist_ok=True)
    settings.datasets_dir.mkdir(parents=True, exist_ok=True)
    settings.documents_dir.mkdir(parents=True, exist_ok=True)
    return settings
