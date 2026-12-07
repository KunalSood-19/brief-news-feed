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

    def following_ids(self, user_id: int) -> list[int]:
        result = self._client.get_json(f"/internal/follows/{user_id}/following-ids")
        return [int(value) for value in result.get("user_ids", [])]

    def close(self) -> None:
        self._client.close()


class PostServiceClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "post-service",
            settings.post_service_url,
            settings.internal_token,
        )

    def candidates(
        self,
        *,
        viewer_id: int,
        author_ids: list[int],
        limit: int,
        cursor: str | None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "viewer_id": viewer_id,
            "author_ids": ",".join(str(value) for value in author_ids),
            "limit": limit,
        }
        if cursor:
            params["cursor"] = cursor
        return self._client.get_json("/internal/posts/candidates", params=params)

    def visibility_batch(self, post_ids: list[int], viewer_id: int) -> list[dict[str, Any]]:
        result = self._client.post_json(
            "/internal/posts/visibility/batch",
            {"post_ids": post_ids, "viewer_id": viewer_id},
            retry_safe=True,
        )
        return list(result.get("items", []))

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


class InteractionClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "interaction-service",
            settings.interaction_service_url,
            settings.internal_token,
        )

    def summaries(self, post_ids: list[int], viewer_id: int) -> dict[str, dict[str, Any]]:
        if not post_ids:
            return {}
        result = self._client.post_json(
            "/internal/interactions/summaries",
            {"post_ids": post_ids, "viewer_id": viewer_id},
            retry_safe=True,
        )
        return dict(result.get("items", {}))

    def close(self) -> None:
        self._client.close()
