from __future__ import annotations

import os
import tempfile
import uuid

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_auth_test_{uuid.uuid4().hex}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-jwt-secret-" + "a" * 48
os.environ["INTERNAL_TOKEN"] = "test-internal-token-" + "b" * 32
os.environ["ENVIRONMENT"] = "test"
os.environ["EVENT_TRANSPORT"] = "disabled"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main as main_module
from app.main import app
from app.models import AuthUser, Base, OutboxEvent, RefreshToken


class FakeUserService:
    def __init__(self) -> None:
        self.calls: list[tuple[int, str, str]] = []

    def ensure_profile(self, user_id: int, username: str, display_name: str) -> None:
        self.calls.append((user_id, username, display_name))


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    app.state.user_service = FakeUserService()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def users():
    return app.state.user_service


@pytest.fixture
def db():
    session = main_module.session_factory()
    try:
        yield session
    finally:
        session.close()


def register_payload(**overrides):
    payload = {
        "email": "maya@example.com",
        "username": "maya",
        "display_name": "Maya Chen",
        "password": "CorrectHorse42",
    }
    payload.update(overrides)
    return payload


def register(client: TestClient, **overrides):
    return client.post("/api/v1/auth/register", json=register_payload(**overrides))


def csrf() -> dict[str, str]:
    return {"X-Requested-With": "brief"}
