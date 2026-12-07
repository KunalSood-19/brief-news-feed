from __future__ import annotations

import os
import tempfile
import uuid
from datetime import datetime, timezone

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_interaction_test_{uuid.uuid4().hex}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-jwt-secret-" + "a" * 48
os.environ["INTERNAL_TOKEN"] = "test-internal-token-" + "b" * 32
os.environ["ENVIRONMENT"] = "test"
os.environ["EVENT_TRANSPORT"] = "disabled"

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.config import settings
from app.main import app
from app.models import Base
from brief_common.errors import DependencyUnavailable
from brief_common.security import create_access_token


class FakePostService:
    def __init__(self) -> None:
        self.visible: set[int] = set()
        self.fail = False
        self.visibility_calls = 0

    def visibility(self, post_id: int, viewer_id: int):
        self.visibility_calls += 1
        if self.fail:
            raise DependencyUnavailable("post-service")
        return {"visible": post_id in self.visible, "reason": None, "post": None}

    def close(self) -> None:
        pass


class FakeUserService:
    def __init__(self) -> None:
        self.profiles: dict[int, dict] = {}
        self.fail = False

    def add(self, user_id: int) -> None:
        self.profiles[user_id] = {
            "user_id": user_id,
            "username": f"user{user_id}",
            "display_name": f"User {user_id}",
            "profile_image_url": None,
        }

    def batch(self, user_ids: list[int]):
        if self.fail:
            raise DependencyUnavailable("user-service")
        return [self.profiles[uid] for uid in user_ids if uid in self.profiles]

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    posts = FakePostService()
    posts.visible = set(range(1, 20))
    app.state.posts = posts
    users = FakeUserService()
    for user_id in range(1, 10):
        users.add(user_id)
    app.state.users = users
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def posts():
    return app.state.posts


@pytest.fixture
def users():
    return app.state.users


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
        "source_service": "post-service",
        "entity_id": str(entity_id),
        "payload": payload,
        "correlation_id": None,
    }
