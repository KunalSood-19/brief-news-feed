from __future__ import annotations

from typing import Any

from brief_common.http import ServiceClient

from .config import Settings


class PostServiceClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "post-service",
            settings.post_service_url,
            settings.internal_token,
        )

    def visibility(self, post_id: int, viewer_id: int) -> dict[str, Any]:
        return self._client.post_json(
            "/internal/posts/visibility",
            {"post_id": post_id, "viewer_id": viewer_id},
            retry_safe=True,
        )

    def get_post(self, post_id: int) -> dict[str, Any] | None:
        return self._client.get_json(
            f"/internal/posts/detail/{post_id}", allow_404=True
        )

    def set_status(
        self,
        post_id: int,
        status: str,
        actor_id: int,
        reason: str,
    ) -> dict[str, Any]:
        return self._client.post_json(
            f"/internal/posts/{post_id}/status",
            {"status": status, "actor_id": actor_id, "reason": reason},
            retry_safe=True,
        )

    def close(self) -> None:
        self._client.close()


class UserServiceClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "user-service",
            settings.user_service_url,
            settings.internal_token,
        )

    def batch(self, user_ids: list[int]) -> list[dict[str, Any]]:
        if not user_ids:
            return []
        result = self._client.post_json(
            "/internal/profiles/batch",
            {"user_ids": user_ids},
            retry_safe=True,
        )
        return list(result.get("items", []))

    def close(self) -> None:
        self._client.close()
