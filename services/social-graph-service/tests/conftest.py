from __future__ import annotations

import os
import tempfile
import uuid

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_social_test_{uuid.uuid4().hex}.db")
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


class FakeUserService:
    def __init__(self) -> None:
        self.profiles: dict[int, dict] = {}

    def add(self, user_id: int, username: str | None = None) -> None:
        self.profiles[user_id] = {
            "user_id": user_id,
            "username": username or f"user{user_id}",
            "display_name": f"User {user_id}",
            "profile_image_url": None,
        }

    def profile(self, user_id: int):
        return self.profiles.get(user_id)

    def batch(self, user_ids: list[int]):
        return [self.profiles[uid] for uid in user_ids if uid in self.profiles]


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    fake = FakeUserService()
    for uid in range(1, 11):
        fake.add(uid)
    app.state.users = fake
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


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
