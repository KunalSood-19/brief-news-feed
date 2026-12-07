from __future__ import annotations

import io
import os
import tempfile
import uuid

TEST_DB = os.path.join(tempfile.gettempdir(), f"brief_media_test_{uuid.uuid4().hex}.db")
TEST_MEDIA_DIR = os.path.join(tempfile.gettempdir(), f"brief_media_files_{uuid.uuid4().hex}")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-jwt-secret-" + "a" * 48
os.environ["INTERNAL_TOKEN"] = "test-internal-token-" + "b" * 32
os.environ["ENVIRONMENT"] = "test"
os.environ["EVENT_TRANSPORT"] = "disabled"
os.environ["MEDIA_STORAGE"] = "local"
os.environ["MEDIA_LOCAL_DIR"] = TEST_MEDIA_DIR

from PIL import Image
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

    def visibility(self, post_id: int, viewer_id: int):
        if self.fail:
            raise DependencyUnavailable("post-service")
        return {"visible": post_id in self.visible, "reason": None, "post": None}

    def get_post(self, post_id: int):
        if self.fail:
            raise DependencyUnavailable("post-service")
        if post_id not in self.visible:
            return None
        return {"post_id": post_id, "status": "ACTIVE"}

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(main_module.engine)
    Base.metadata.create_all(main_module.engine)
    posts = FakePostService()
    posts.visible = set(range(1, 20))
    app.state.posts = posts
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def posts():
    return app.state.posts


def auth_headers(user_id: int = 1, role: str = "USER") -> dict[str, str]:
    token, _, _ = create_access_token(
        user_id=user_id, username=f"user{user_id}", role=role, settings=settings
    )
    return {"Authorization": f"Bearer {token}"}


def internal_headers() -> dict[str, str]:
    return {"X-Internal-Token": settings.internal_token}


def image_bytes(
    size: tuple[int, int] = (800, 600),
    fmt: str = "PNG",
    color: tuple[int, int, int] = (40, 90, 140),
) -> bytes:
    image = Image.new("RGB", size, color)
    output = io.BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


def upload(
    client: TestClient,
    *,
    user_id: int = 1,
    purpose: str = "POST",
    data: bytes | None = None,
    filename: str = "photo.png",
    content_type: str = "image/png",
):
    return client.post(
        "/api/v1/media",
        files={"file": (filename, data if data is not None else image_bytes(), content_type)},
        data={"purpose": purpose},
        headers=auth_headers(user_id),
    )
