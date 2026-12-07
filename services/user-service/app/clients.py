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

    def counts(self, user_id: int) -> dict[str, int]:
        return self._client.get_json(f"/internal/users/{user_id}/counts")

    def status(self, viewer_id: int, target_id: int) -> dict[str, bool]:
        return self._client.get_json(
            "/internal/relationships/status",
            params={"viewer_id": viewer_id, "target_id": target_id},
        )

    def batch_status(self, viewer_id: int, user_ids: list[int]) -> dict[str, dict[str, bool]]:
        result = self._client.post_json(
            "/internal/relationships/batch",
            {"viewer_id": viewer_id, "user_ids": user_ids},
            retry_safe=True,
        )
        return result.get("items", {})

    def following_ids(self, user_id: int) -> list[int]:
        result = self._client.get_json(f"/internal/follows/{user_id}/following-ids")
        return list(result.get("user_ids", []))

    def blocked_ids(self, user_id: int) -> list[int]:
        result = self._client.get_json(f"/internal/blocks/{user_id}/ids")
        return list(result.get("user_ids", []))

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

    def close(self) -> None:
        self._client.close()
