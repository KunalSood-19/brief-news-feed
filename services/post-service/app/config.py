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

    service_name: str = "post-service"
    database_url: str = "sqlite:///./.local/post.db"
    social_graph_service_url: str = "http://localhost:8003"
    media_service_url: str = "http://localhost:8007"
    max_body_length: int = 1000


settings = Settings()
