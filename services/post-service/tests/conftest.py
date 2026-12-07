from __future__ import annotations

import os
import tempfile
import uuid

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_post_test_{uuid.uuid4().hex}.db")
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
from brief_common.security import create_access_token


class FakeSocialGraph:
    def __init__(self) -> None:
        self.blocked: dict[int, set[int]] = {}

    def blocked_ids(self, user_id: int) -> set[int]:
        return set(self.blocked.get(user_id, set()))

    def is_blocked(self, user_a: int, user_b: int) -> bool:
        return user_b in self.blocked.get(user_a, set()) or user_a in self.blocked.get(
            user_b, set()
        )


class FakeMedia:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}
        self.attached: list[tuple[str, int, int]] = []
        self.detached: list[tuple[str, int]] = []

    def add(
        self,
        media_id: str,
        owner_id: int = 1,
        purpose: str = "POST",
        status: str = "PENDING",
        post_id: int | None = None,
    ) -> None:
        self.items[media_id] = {
            "media_id": media_id,
            "owner_id": owner_id,
            "purpose": purpose,
            "status": status,
            "post_id": post_id,
        }

    def metadata(self, media_id: str):
        return self.items.get(media_id)

    def attach(self, media_id: str, post_id: int, owner_id: int) -> None:
        self.attached.append((media_id, post_id, owner_id))
        if media_id in self.items:
            self.items[media_id]["post_id"] = post_id

    def detach(self, media_id: str, post_id: int) -> None:
        self.detached.append((media_id, post_id))
        if media_id in self.items and self.items[media_id].get("post_id") == post_id:
            self.items[media_id]["post_id"] = None


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    app.state.social_graph = FakeSocialGraph()
    app.state.media = FakeMedia()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def social():
    return app.state.social_graph


@pytest.fixture
def media():
    return app.state.media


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


def create_post(client: TestClient, body: str = "Hello Brief", user_id: int = 1, key: str | None = None, **kwargs):
    headers = auth_headers(user_id)
    if key is not None:
        headers["Idempotency-Key"] = key
    return client.post("/api/v1/posts", json={"body": body, **kwargs}, headers=headers)
