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

    service_name: str = "interaction-service"
    database_url: str = "sqlite:///./.local/interaction.db"
    post_service_url: str = "http://localhost:8004"
    user_service_url: str = "http://localhost:8002"
    max_comment_length: int = 1000


settings = Settings()
