from __future__ import annotations

from typing import Literal

from pydantic_settings import SettingsConfigDict

from brief_common.config import BaseServiceSettings


class Settings(BaseServiceSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = "media-service"
    database_url: str = "sqlite:///./.local/media.db"
    post_service_url: str = "http://localhost:8004"

    media_storage: Literal["local", "s3"] = "local"
    media_local_dir: str = "./.local/media"
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "brief-media"
    s3_region: str = "us-east-1"

    max_upload_bytes: int = 8 * 1024 * 1024
    max_image_pixels: int = 24_000_000
    max_image_dimension: int = 2048
    avatar_dimension: int = 512
    webp_quality: int = 82


settings = Settings()
