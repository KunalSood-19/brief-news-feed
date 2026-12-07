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

    service_name: str = "feed-service"
    database_url: str = "sqlite:///./.local/feed.db"
    social_graph_service_url: str = "http://localhost:8003"
    post_service_url: str = "http://localhost:8004"
    user_service_url: str = "http://localhost:8002"
    interaction_service_url: str = "http://localhost:8006"

    feed_cache_ttl_seconds: int = 30
    following_projection_ttl_seconds: int = 60
    max_cached_followers: int = 5000
    max_feed_limit: int = 50


settings = Settings()
