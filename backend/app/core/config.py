"""Application configuration with strict environment validation and Vercel serverless support."""

from functools import lru_cache
import os
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "SuperMarket Enterprise Inventory API"
    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    SERVERLESS_MODE: bool = False

    DATABASE_URL: str = "postgresql+psycopg://supermarket_app:CHANGE_ME@localhost:5432/supermarket_inventory"
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=100)

    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=60)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    PASSWORD_RESET_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=120)

    FIELD_ENCRYPTION_KEY: str = ""
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )
    CORS_ORIGIN_REGEX: str | None = None

    RATE_LIMIT_LOGIN_PER_MINUTE: int = Field(default=10, ge=1)
    RATE_LIMIT_API_PER_MINUTE: int = Field(default=180, ge=10)
    BILLING_WEBHOOK_MAX_SKEW_SECONDS: int = Field(default=300, ge=30, le=3600)

    MAX_FAILED_LOGIN_ATTEMPTS: int = Field(default=5, ge=3, le=20)
    ACCOUNT_LOCKOUT_MINUTES: int = Field(default=15, ge=1, le=120)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            stripped = v.strip()
            if stripped.startswith("["):
                import json

                return list(json.loads(stripped))
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return list(v)

    @model_validator(mode="after")
    def validate_and_normalize(self) -> "Settings":
        if os.getenv("VERCEL") == "1":
            self.SERVERLESS_MODE = True

        for env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = os.getenv(env_key)
            if host:
                origin = f"https://{host}" if not host.startswith("http") else host
                if origin not in self.CORS_ORIGINS:
                    self.CORS_ORIGINS.append(origin)

        if self.SERVERLESS_MODE and not self.CORS_ORIGIN_REGEX:
            self.CORS_ORIGIN_REGEX = r"^https://.*\.vercel\.app$"

        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgres://") :]
        elif self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgresql://") :]

        if self.ENVIRONMENT in ("staging", "production"):
            if "CHANGE_ME" in self.JWT_SECRET_KEY or "dev-only" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters and non-default in staging/production.")
            if "CHANGE_ME" in self.DATABASE_URL:
                raise ValueError("DATABASE_URL must not contain placeholder credentials in staging/production.")
            if not self.FIELD_ENCRYPTION_KEY or "CHANGE_ME" in self.FIELD_ENCRYPTION_KEY:
                raise ValueError("FIELD_ENCRYPTION_KEY must be configured in staging/production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
