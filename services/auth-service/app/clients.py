from __future__ import annotations

from brief_common.http import ServiceClient

from .config import Settings


class UserServiceClient:
    """Synchronous, idempotent profile provisioning during registration."""

    def __init__(self, settings: Settings) -> None:
        self._client = ServiceClient(
            "user-service",
            settings.user_service_url,
            settings.internal_token,
            timeout_seconds=5.0,
            max_attempts=2,
        )

    def ensure_profile(self, user_id: int, username: str, display_name: str) -> None:
        self._client.put_json(
            f"/internal/profiles/{user_id}",
            {"username": username, "display_name": display_name},
        )

    def close(self) -> None:
        self._client.close()
