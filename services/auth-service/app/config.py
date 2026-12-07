from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from brief_common.config import BaseServiceSettings


class Settings(BaseServiceSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = "auth-service"
    database_url: str = "sqlite:///./.local/auth.db"
    user_service_url: str = "http://localhost:8002"
    refresh_token_ttl_days: int = 30
    refresh_cookie_name: str = "brief_refresh"


settings = Settings()
