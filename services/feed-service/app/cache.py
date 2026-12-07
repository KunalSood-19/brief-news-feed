from __future__ import annotations

import json
from typing import Any

from redis import Redis
from redis.exceptions import RedisError

from brief_common.logging import get_logger

from .config import Settings

logger = get_logger("brief.feed.cache")

KEY_PREFIX = "brief:feed:v1"


class FeedCache:
    """Redis cache for the first page of a home feed.

    Only candidate post IDs and the next cursor are cached. Post bodies,
    authors and interaction counts are always hydrated fresh, and visibility is
    always revalidated before anything is returned.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Redis | None = None
        self._disabled = not bool(settings.redis_url)

    @property
    def enabled(self) -> bool:
        return not self._disabled and self._client is not None

    @property
    def client(self) -> Redis | None:
        if self._disabled:
            return None
        if self._client is None:
            try:
                self._client = Redis.from_url(
                    self._settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
            except Exception:
                logger.warning("feed_cache_init_failed", exc_info=True)
                self._disabled = True
                return None
        return self._client

    def reset(self, client: Redis | None) -> None:
        """Test hook: replace the Redis client (or disable the cache)."""
        self._client = client
        self._disabled = client is None

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass

    @staticmethod
    def _key(viewer_id: int, limit: int) -> str:
        return f"{KEY_PREFIX}:{viewer_id}:{limit}"

    def get_first_page(self, viewer_id: int, limit: int) -> dict[str, Any] | None:
        client = self.client
        if client is None:
            return None
        try:
            raw = client.get(self._key(viewer_id, limit))
        except RedisError:
            logger.warning("feed_cache_read_failed", extra={"viewer_id": viewer_id})
            return None
        if not raw:
            return None
        try:
            payload = json.loads(raw)
            post_ids = [int(value) for value in payload.get("post_ids", [])]
        except (TypeError, ValueError):
            logger.warning("feed_cache_corrupt", extra={"viewer_id": viewer_id})
            return None
        return {"post_ids": post_ids, "next_cursor": payload.get("next_cursor")}

    def set_first_page(
        self,
        viewer_id: int,
        limit: int,
        post_ids: list[int],
        next_cursor: str | None,
    ) -> None:
        client = self.client
        if client is None:
            return
        payload = json.dumps({"post_ids": post_ids, "next_cursor": next_cursor})
        try:
            client.setex(
                self._key(viewer_id, limit),
                self._settings.feed_cache_ttl_seconds,
                payload,
            )
        except RedisError:
            logger.warning("feed_cache_write_failed", extra={"viewer_id": viewer_id})

    def invalidate_users(self, user_ids: list[int]) -> None:
        client = self.client
        if client is None or not user_ids:
            return
        for user_id in dict.fromkeys(int(value) for value in user_ids):
            pattern = f"{KEY_PREFIX}:{user_id}:*"
            try:
                batch: list[str] = []
                for key in client.scan_iter(match=pattern, count=100):
                    batch.append(key)
                    if len(batch) >= 100:
                        client.delete(*batch)
                        batch.clear()
                if batch:
                    client.delete(*batch)
            except RedisError:
                logger.warning("feed_cache_invalidate_failed", extra={"viewer_id": user_id})


def build_cache(settings: Settings) -> FeedCache:
    return FeedCache(settings)
