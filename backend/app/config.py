"""Application configuration strictly targeting PostgreSQL across dev, test, and prod."""

from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    APP_NAME: str = "Swiggy Campus Connect API"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"

    DATABASE_URL: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/swiggy_campus_connect"
    )
    TEST_DATABASE_URL: str | None = None

    # Security & JWT (short-lived access tokens + rotating refresh tokens)
    JWT_SECRET_KEY: str = "swiggy-campus-connect-dev-secret-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate Limiting & Brute Force Protection
    RATE_LIMIT_LOGIN_PER_MIN: int = 12
    RATE_LIMIT_OTP_PER_MIN: int = 5
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15

    # File Uploads
    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    MAX_UPLOAD_MB: int = 5

    # Payment Gateway (Razorpay Sandbox / Live)
    PAYMENT_GATEWAY: str = "razorpay"
    PAYMENT_SANDBOX_MODE: bool = True
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = "scc_sandbox_webhook_secret_dev_only"

    # Email / OTP / SMS / Push / Optional LLM
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@swiggycampus.in"
    SMS_API_KEY: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_postgres_url(cls, value: str) -> str:
        """Ensure the configured database URL uses PostgreSQL."""
        normalized = value.strip()
        if not (
            normalized.startswith("postgresql://")
            or normalized.startswith("postgresql+psycopg://")
            or normalized.startswith("postgresql+psycopg2://")
        ):
            raise ValueError(
                "DATABASE_URL must be a PostgreSQL connection string "
                "(e.g. postgresql+psycopg://user:pass@localhost:5432/swiggy_campus_connect)."
            )
        return normalized

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_razorpay_live_configured(self) -> bool:
        """True only when non-empty Razorpay live/test API credentials are configured."""
        return bool(self.RAZORPAY_KEY_ID.strip() and self.RAZORPAY_KEY_SECRET.strip()) and not self.PAYMENT_SANDBOX_MODE

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST.strip() and self.SMTP_USER.strip() and self.SMTP_PASSWORD.strip())


settings = Settings()
