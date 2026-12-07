from __future__ import annotations

from typing import Any

from brief_common.http import ServiceClient

from .config import Settings


class SocialGraphClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "social-graph-service",
            settings.social_graph_service_url,
            settings.internal_token,
        )

    def blocked_ids(self, user_id: int) -> set[int]:
        result = self._client.get_json(f"/internal/blocks/{user_id}/ids")
        return set(result.get("user_ids", []))

    def is_blocked(self, user_a: int, user_b: int) -> bool:
        result = self._client.get_json(
            "/internal/blocks/check",
            params={"user_a": user_a, "user_b": user_b},
        )
        return bool(result.get("blocked"))

    def close(self) -> None:
        self._client.close()


class MediaClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "media-service",
            settings.media_service_url,
            settings.internal_token,
        )

    def metadata(self, media_id: str) -> dict[str, Any] | None:
        return self._client.get_json(f"/internal/media/{media_id}", allow_404=True)

    def attach(self, media_id: str, post_id: int, owner_id: int) -> None:
        self._client.post_json(
            f"/internal/media/{media_id}/attach",
            {"post_id": post_id, "owner_id": owner_id},
            retry_safe=True,
        )

    def detach(self, media_id: str, post_id: int) -> None:
        self._client.post_json(
            f"/internal/media/{media_id}/detach",
            {"post_id": post_id},
            retry_safe=True,
        )

    def close(self) -> None:
        self._client.close()
