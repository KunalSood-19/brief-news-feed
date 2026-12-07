"""Base configuration shared by all Brief services."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_MARKERS = (
    "change-me",
    "change_me",
    "changeme",
    "dev-only",
    "local-dev",
    "example",
    "your-",
    "replace-me",
)


def _looks_like_placeholder(value: str | None) -> bool:
    if not value:
        return True
    lowered = value.lower()
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


class BaseServiceSettings(BaseSettings):
    """Environment-driven configuration.

    Every service defines a subclass with its own ``service_name`` default and
    any service-specific settings. Secrets are never hardcoded; local values
    live in a git-ignored ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = "brief-service"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    version: str = "1.0.0"

    database_url: str = "sqlite:///./.local/data/service.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False
    allow_sqlite_in_production: bool = False

    jwt_secret: str = Field(min_length=32)
    jwt_issuer: str = "brief-auth"
    jwt_audience: str = "brief-api"
    access_token_ttl_seconds: int = 900
    cursor_secret: str | None = None

    internal_token: str = Field(min_length=16)

    redis_url: str | None = None
    rabbitmq_url: str | None = None
    event_transport: Literal["rabbitmq", "http", "disabled"] = "disabled"
    event_subscribers: str = ""
    event_exchange: str = "brief.events"
    outbox_poll_seconds: float = 1.0

    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    public_base_url: str = "http://localhost:8080"
    allow_insecure_http: bool = False

    # Registration / verification. Disabled locally and in tests so the demo and
    # smoke flows stay simple; production defaults to requiring verification.
    require_email_verification: bool = False
    allow_unverified_registration: bool = False
    email_transport: Literal["log", "smtp"] = "log"
    email_from: str = "Brief <no-reply@brief.local>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = 10.0
    verification_token_ttl_hours: int = 24
    password_reset_token_ttl_minutes: int = 60

    # Upload scanning (media-service only). Empty host disables scanning.
    clamav_host: str | None = None
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 10.0
    clamav_fail_closed: bool = True

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def _production_safety(self) -> "BaseServiceSettings":
        """Reject unsafe defaults when the service is configured as production."""
        if self.environment != "production":
            return self

        problems: list[str] = []
        if _looks_like_placeholder(self.jwt_secret) or len(self.jwt_secret) < 48:
            problems.append("JWT_SECRET must be a unique value of at least 48 characters")
        if _looks_like_placeholder(self.internal_token) or len(self.internal_token) < 32:
            problems.append("INTERNAL_TOKEN must be a unique value of at least 32 characters")
        if not self.cursor_secret:
            problems.append("CURSOR_SECRET is required in production")
        elif _looks_like_placeholder(self.cursor_secret) or len(self.cursor_secret) < 32:
            problems.append("CURSOR_SECRET must be a unique value of at least 32 characters")
        elif self.cursor_secret == self.jwt_secret:
            problems.append("CURSOR_SECRET must differ from JWT_SECRET")
        if not self.public_base_url.startswith("https://") and not self.allow_insecure_http:
            problems.append("PUBLIC_BASE_URL must use https:// in production")
        origins = self.cors_origin_list
        if not origins:
            problems.append("CORS_ORIGINS must list at least one explicit origin in production")
        elif "*" in origins:
            problems.append("CORS_ORIGINS must list explicit origins, not '*'")
        elif not self.allow_insecure_http and any(
            not origin.startswith("https://") for origin in origins
        ):
            problems.append("CORS_ORIGINS must use https:// in production")
        if self.database_url.startswith("sqlite") and not self.allow_sqlite_in_production:
            problems.append("DATABASE_URL must not be SQLite in production")
        if self.event_transport != "rabbitmq":
            problems.append("EVENT_TRANSPORT must be 'rabbitmq' in production")
        if not self.redis_url:
            problems.append("REDIS_URL is required in production")
        if not self.require_email_verification and not self.allow_unverified_registration:
            problems.append(
                "REQUIRE_EMAIL_VERIFICATION must be true in production, or set "
                "ALLOW_UNVERIFIED_REGISTRATION=true to explicitly accept open registration"
            )
        if self.require_email_verification and self.allow_unverified_registration:
            problems.append(
                "REQUIRE_EMAIL_VERIFICATION and ALLOW_UNVERIFIED_REGISTRATION are mutually exclusive"
            )
        if self.email_transport != "smtp":
            problems.append("EMAIL_TRANSPORT must be 'smtp' in production")
        elif not self.smtp_host or not self.smtp_username or not self.smtp_password:
            problems.append(
                "SMTP_HOST, SMTP_USERNAME and SMTP_PASSWORD are required in production"
            )

        if problems:
            joined = "; ".join(problems)
            raise ValueError(f"unsafe production configuration: {joined}")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def event_subscriber_list(self) -> list[str]:
        return [url.strip() for url in self.event_subscribers.split(",") if url.strip()]

    @property
    def effective_cursor_secret(self) -> str:
        return self.cursor_secret or self.jwt_secret


def get_settings(settings_cls: type[BaseServiceSettings]) -> BaseServiceSettings:
    """Cached settings accessor for a concrete settings class."""
    return _cached(settings_cls)


@lru_cache(maxsize=None)
def _cached(settings_cls: type[BaseServiceSettings]) -> BaseServiceSettings:
    return settings_cls()
