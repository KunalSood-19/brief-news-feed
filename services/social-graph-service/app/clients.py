from __future__ import annotations

from typing import Any

from brief_common.http import ServiceClient

from .config import Settings


class UserServiceClient:
    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "user-service",
            settings.user_service_url,
            settings.internal_token,
        )

    def profile(self, user_id: int) -> dict[str, Any] | None:
        return self._client.get_json(f"/internal/profiles/{user_id}", allow_404=True)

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
