"""Application configuration loaded from environment variables."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CrossSignal AI"
    app_version: str = "2.1.0"
    environment: str = "development"
    # Empty keeps unqualified numbers local. Set IN for an Indian workspace.
    default_phone_region: str = ""
    semantic_provider: str = "tfidf"
    semantic_model_path: str = ""
    spacy_model_path: str = ""
    semantic_batch_size: int = Field(32, ge=1, le=256)
    semantic_cache_size: int = Field(512, ge=0, le=8192)
    bootstrap_workspace: bool = False
    seed_development_users: bool = True

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'crosssignal.db').as_posix()}"
    upload_dir: str = str(BACKEND_DIR / "uploads")
    export_dir: str = str(BACKEND_DIR / "exports")
    model_dir: str = str(BACKEND_DIR / "models")
    backup_dir: str = str(BACKEND_DIR / "backups")

    urlhaus_api_key: str = ""
    urlhaus_endpoint: str = "https://urlhaus-api.abuse.ch/v1/url/"
    urlhaus_timeout_seconds: float = 6.0

    allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000"
    )
    max_upload_bytes: int = Field(5 * 1024 * 1024, gt=0)

    # Authentication & RBAC
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    access_token_expire_minutes: int = Field(120, gt=0)
    require_auth: bool = True
    api_auth_token: str = ""

    # Default configurable correlation weights (normalized in scoring.py)
    weight_exact_entity: float = 0.36
    weight_rarity: float = 0.22
    weight_semantic: float = 0.22
    weight_temporal: float = 0.12
    weight_threat_intel: float = 0.08

    # Configurable priority thresholds (0-1 normalized heuristic score)
    high_priority_threshold: float = 0.68
    medium_priority_threshold: float = 0.42
    low_priority_threshold: float = 0.22
    temporal_window_hours: int = 72

    @model_validator(mode="after")
    def validate_environment(self):
        if not self.secret_key.strip():
            raise ValueError("A signing secret cannot be empty")
        if "*" in self.cors_origins_list:
            raise ValueError("Use explicit CORS origins with credentials")
        if self.semantic_provider not in ("tfidf", "sentence_transformer", "hybrid"):
            raise ValueError("Unsupported semantic provider")
        if self.environment.lower() not in {"development", "test", "demo"}:
            if not self.require_auth or "secret_key" not in self.model_fields_set or len(self.secret_key) < 32:
                raise ValueError("Production requires authentication and an explicit stable signing secret")
            if self.bootstrap_workspace:
                raise ValueError("Dataset bootstrap is restricted to development")
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def ensure_directories(self) -> None:
        Path(self.upload_dir).mkdir(parents=True, exist_ok=True)
        Path(self.export_dir).mkdir(parents=True, exist_ok=True)
        Path(self.model_dir).mkdir(parents=True, exist_ok=True)
        Path(self.backup_dir).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
