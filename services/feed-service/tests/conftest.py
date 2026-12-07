from __future__ import annotations

import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_feed_test_{uuid.uuid4().hex}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-jwt-secret-" + "a" * 48
os.environ["INTERNAL_TOKEN"] = "test-internal-token-" + "b" * 32
os.environ["ENVIRONMENT"] = "test"
os.environ["EVENT_TRANSPORT"] = "disabled"
os.environ["REDIS_URL"] = ""

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.config import settings
from app.main import app
from app.models import Base
from brief_common.errors import DependencyUnavailable
from brief_common.security import create_access_token


class FakeSocialGraph:
    def __init__(self) -> None:
        self.following: dict[int, set[int]] = {}
        self.fail = False
        self.calls = 0

    def following_ids(self, user_id: int) -> list[int]:
        self.calls += 1
        if self.fail:
            raise DependencyUnavailable("social-graph-service")
        return sorted(self.following.get(user_id, set()))

    def close(self) -> None:
        pass


class FakePostService:
    def __init__(self) -> None:
        self.posts: dict[int, dict] = {}
        self.hidden: set[int] = set()
        self.fail_visibility = False
        self.candidates_calls = 0
        self.visibility_calls = 0
        self._next_id = 1
        self._clock = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    def add(
        self,
        author_id: int,
        body: str,
        *,
        status: str = "ACTIVE",
        post_id: int | None = None,
    ) -> dict:
        post_id = post_id or self._next_id
        self._next_id = max(self._next_id, post_id + 1)
        self._clock = self._clock + timedelta(seconds=1)
        post = {
            "post_id": post_id,
            "author_id": author_id,
            "body": body,
            "media_id": None,
            "media_url": None,
            "status": status,
            "created_at": self._clock.isoformat(),
            "updated_at": self._clock.isoformat(),
        }
        self.posts[post_id] = post
        return post

    def candidates(self, *, viewer_id: int, author_ids: list[int], limit: int, cursor: str | None):
        self.candidates_calls += 1
        authors = set(author_ids)
        rows = [
            post
            for post in self.posts.values()
            if post["author_id"] in authors
            and post["status"] == "ACTIVE"
            and post["post_id"] not in self.hidden
        ]
        rows.sort(key=lambda item: (item["created_at"], item["post_id"]), reverse=True)
        if cursor:
            rows = [post for post in rows if post["post_id"] < int(cursor)]
        page = rows[:limit]
        next_cursor = str(page[-1]["post_id"]) if len(rows) > limit and page else None
        return {"items": page, "next_cursor": next_cursor}

    def visibility_batch(self, post_ids: list[int], viewer_id: int):
        self.visibility_calls += 1
        if self.fail_visibility:
            raise DependencyUnavailable("post-service")
        result = []
        for post_id in post_ids:
            post = self.posts.get(post_id)
            if post is None or post["status"] != "ACTIVE" or post_id in self.hidden:
                continue
            result.append(post)
        return result

    def close(self) -> None:
        pass


class FakeUserService:
    def __init__(self) -> None:
        self.profiles: dict[int, dict] = {}
        self.fail = False

    def add(self, user_id: int, username: str | None = None) -> None:
        self.profiles[user_id] = {
            "user_id": user_id,
            "username": username or f"user{user_id}",
            "display_name": f"User {user_id}",
            "profile_image_url": None,
        }

    def batch(self, user_ids: list[int]):
        if self.fail:
            raise DependencyUnavailable("user-service")
        return [self.profiles[uid] for uid in user_ids if uid in self.profiles]

    def close(self) -> None:
        pass


class FakeInteractionService:
    def __init__(self) -> None:
        self.summaries_map: dict[int, dict] = {}
        self.fail = False

    def summaries(self, post_ids: list[int], viewer_id: int):
        if self.fail:
            raise DependencyUnavailable("interaction-service")
        return {
            str(post_id): self.summaries_map.get(
                post_id, {"likes_count": 0, "comments_count": 0, "liked_by_me": False}
            )
            for post_id in post_ids
        }

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    app.state.social_graph = FakeSocialGraph()
    app.state.posts = FakePostService()
    app.state.users = FakeUserService()
    app.state.interactions = FakeInteractionService()
    app.state.cache.reset(fakeredis.FakeRedis(decode_responses=True))
    yield
    app.state.cache.reset(None)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def social():
    return app.state.social_graph


@pytest.fixture
def posts():
    return app.state.posts


@pytest.fixture
def users():
    return app.state.users


@pytest.fixture
def interactions():
    return app.state.interactions


@pytest.fixture
def cache():
    return app.state.cache


@pytest.fixture
def db():
    session = main_module.session_factory()
    try:
        yield session
    finally:
        session.close()


def auth_headers(user_id: int = 1, role: str = "USER") -> dict[str, str]:
    token, _, _ = create_access_token(
        user_id=user_id, username=f"user{user_id}", role=role, settings=settings
    )
    return {"Authorization": f"Bearer {token}"}


def internal_headers() -> dict[str, str]:
    return {"X-Internal-Token": settings.internal_token}


def event_envelope(event_type: str, payload: dict, entity_id: int = 1) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "event_version": 1,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "source_service": "test-service",
        "entity_id": str(entity_id),
        "payload": payload,
        "correlation_id": None,
    }
