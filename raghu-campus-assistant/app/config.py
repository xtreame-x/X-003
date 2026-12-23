from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "testing", "production"] = "development"
    app_name: str = "Raghu Campus Assistant API"
    app_version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'campus_assistant.db').as_posix()}"
    storage_dir: Path = BASE_DIR / "data" / "documents"
    max_upload_size_mb: int = Field(default=15, ge=1, le=100)

    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000,http://localhost:3000"

    # Staff authentication (students never log in)
    staff_username: str = "admin"
    staff_password: str = "ChangeMe-RaghuStaff-2026!"
    staff_display_name: str = "Academic Office Desk"
    jwt_secret_key: str = ""
    jwt_expire_minutes: int = Field(default=480, ge=15, le=10080)
    jwt_algorithm: str = "HS256"

    # Dual-mode RAG configuration
    embedding_provider: Literal["local", "gemini"] = "local"
    generator_provider: Literal["local", "gemini"] = "local"
    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    gemini_model: str = "gemini-3.5-flash-lite"

    # Retrieval & strict grounding
    retrieval_top_k: int = Field(default=4, ge=1, le=10)
    min_similarity_score: float = Field(default=0.22, ge=0.05, le=0.95)
    local_embedding_dim: int = Field(default=512, ge=128, le=2048)

    # Rate limits (per ephemeral client hash per minute)
    # Default 60/min accommodates campus Wi-Fi NAT bursts while blocking floods.
    chat_rate_limit_per_min: int = Field(default=60, ge=1, le=2000)
    login_rate_limit_per_min: int = Field(default=10, ge=1, le=120)

    # Burst response cache (non-PII repeated questions only; auto-invalidated on doc changes)
    chat_cache_size: int = Field(default=256, ge=0, le=5000)
    chat_cache_ttl_seconds: int = Field(default=300, ge=10, le=3600)

    # Initial seed
    seed_sample_documents: bool = True

    # Fallback copy matching the design system
    office_hours: str = "Admin Block Ground Floor, 9:00 AM – 4:30 PM"
    scholarship_desk: str = "Scholarship Desk, Admin Block Ground Floor (9:00 AM – 4:30 PM)"

    # Optional Gmail SMTP for secondary OTP verification on flagged complaints
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @model_validator(mode="after")
    def _validate_security_and_paths(self) -> "Settings":
        if not self.storage_dir.is_absolute():
            self.storage_dir = (BASE_DIR / self.storage_dir).resolve()
        else:
            self.storage_dir = self.storage_dir.resolve()

        if self.database_url.startswith("sqlite:///./"):
            rel = self.database_url.removeprefix("sqlite:///./")
            self.database_url = f"sqlite:///{(BASE_DIR / rel).resolve().as_posix()}"

        if not self.jwt_secret_key:
            if self.app_env == "production":
                raise ValueError("JWT_SECRET_KEY must be set (32+ chars) in production.")
            self.jwt_secret_key = secrets.token_urlsafe(48)
            logging.getLogger(__name__).warning(
                "JWT_SECRET_KEY not set; using an ephemeral secret for %s mode.",
                self.app_env,
            )
        elif self.app_env == "production" and len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production.")

        if self.app_env == "production" and self.staff_password == "ChangeMe-RaghuStaff-2026!":
            raise ValueError("STAFF_PASSWORD must be changed from the default in production.")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
