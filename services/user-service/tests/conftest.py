from __future__ import annotations

import os
import tempfile
import uuid

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_user_test_{uuid.uuid4().hex}.db")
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
        self.following: set[int] = set()
        self.blocked: set[int] = set()
        self.counts_map: dict[int, tuple[int, int]] = {}

    def counts(self, user_id: int) -> dict[str, int]:
        followers, following = self.counts_map.get(user_id, (0, 0))
        return {"followers_count": followers, "following_count": following}

    def status(self, viewer_id: int, target_id: int) -> dict[str, bool]:
        return {
            "following": target_id in self.following,
            "followed_by": viewer_id in self.following,
            "blocked_by_me": target_id in self.blocked,
            "blocked_me": viewer_id in self.blocked,
        }

    def batch_status(self, viewer_id: int, user_ids: list[int]) -> dict[str, dict[str, bool]]:
        return {str(uid): self.status(viewer_id, uid) for uid in user_ids}

    def following_ids(self, user_id: int) -> list[int]:
        return sorted(self.following)

    def blocked_ids(self, user_id: int) -> list[int]:
        return sorted(self.blocked)


class FakeMedia:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}

    def metadata(self, media_id: str):
        return self.items.get(media_id)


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


def auth_headers(user_id: int = 1, username: str = "maya", role: str = "USER") -> dict[str, str]:
    token, _, _ = create_access_token(
        user_id=user_id, username=username, role=role, settings=settings
    )
    return {"Authorization": f"Bearer {token}"}


def internal_headers() -> dict[str, str]:
    return {"X-Internal-Token": settings.internal_token}


def upsert_profile(client: TestClient, user_id: int, username: str, display_name: str):
    return client.put(
        f"/internal/profiles/{user_id}",
        json={"username": username, "display_name": display_name},
        headers=internal_headers(),
    )
