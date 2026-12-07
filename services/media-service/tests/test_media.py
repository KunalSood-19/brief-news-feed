from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.config import settings
from app.main import app
from brief_common.errors import AppError

from .conftest import auth_headers, image_bytes, internal_headers, upload


def test_upload_requires_auth(client):
    response = client.post(
        "/api/v1/media",
        files={"file": ("photo.png", image_bytes(), "image/png")},
        data={"purpose": "POST"},
    )
    assert response.status_code == 401


def test_upload_transcodes_to_webp_and_serves_owner(client):
    response = upload(client)
    assert response.status_code == 201
    body = response.json()
    assert body["purpose"] == "POST"
    assert body["status"] == "READY"
    assert body["width"] == 800
    assert body["height"] == 600
    assert body["content_type"] == "image/webp"
    assert body["url"] == f"/api/v1/media/{body['media_id']}"

    stored = Path(settings.media_local_dir) / "media" / f"{body['media_id']}.webp"
    assert stored.is_file()
    assert stored.read_bytes()[:4] == b"RIFF"

    served = client.get(body["url"], headers=auth_headers(1))
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
    assert Image.open(__import__("io").BytesIO(served.content)).format == "WEBP"

    etag = served.headers["etag"]
    cached = client.get(body["url"], headers={**auth_headers(1), "If-None-Match": etag})
    assert cached.status_code == 304


def test_pending_post_media_is_private_to_owner(client):
    body = upload(client).json()
    other = client.get(body["url"], headers=auth_headers(2))
    assert other.status_code == 404
    anonymous = client.get(body["url"])
    assert anonymous.status_code == 404


def test_avatar_is_cropped_square_and_public(client):
    response = upload(client, purpose="AVATAR", data=image_bytes((900, 600)), filename="me.jpg", content_type="image/jpeg")
    assert response.status_code == 201
    body = response.json()
    assert body["purpose"] == "AVATAR"
    assert body["width"] == 512
    assert body["height"] == 512

    served = client.get(body["url"])
    assert served.status_code == 200
    assert served.headers["cache-control"].startswith("public")


def test_attached_post_media_revalidates_post_visibility(client, posts):
    body = upload(client).json()
    media_id = body["media_id"]
    attach = client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 10, "owner_id": 1},
        headers=internal_headers(),
    )
    assert attach.status_code == 200
    assert attach.json()["post_id"] == 10

    visible = client.get(body["url"], headers=auth_headers(2))
    assert visible.status_code == 200

    anonymous = client.get(body["url"])
    assert anonymous.status_code == 200

    posts.visible.discard(10)
    hidden = client.get(body["url"], headers=auth_headers(2))
    assert hidden.status_code == 404
    hidden_anonymous = client.get(body["url"])
    assert hidden_anonymous.status_code == 404

    posts.fail = True
    failed = client.get(body["url"], headers=auth_headers(2))
    assert failed.status_code == 503

    owner = client.get(body["url"], headers=auth_headers(1))
    assert owner.status_code == 200


def test_invalid_upload_payloads_are_rejected(client):
    empty = upload(client, data=b"")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "EMPTY_FILE"

    not_image = upload(client, data=b"not an image", filename="x.png")
    assert not_image.status_code == 422
    assert not_image.json()["error"]["code"] == "INVALID_IMAGE"

    bmp = upload(client, data=image_bytes(fmt="BMP"), filename="x.bmp", content_type="image/bmp")
    assert bmp.status_code == 415
    assert bmp.json()["error"]["code"] == "UNSUPPORTED_IMAGE"

    oversized = upload(client, data=b"x" * (settings.max_upload_bytes + 1))
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_attach_validates_owner_purpose_and_single_use(client):
    body = upload(client).json()
    media_id = body["media_id"]

    wrong_owner = client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 1, "owner_id": 2},
        headers=internal_headers(),
    )
    assert wrong_owner.status_code == 403

    attached = client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 1, "owner_id": 1},
        headers=internal_headers(),
    )
    assert attached.status_code == 200
    replay = client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 1, "owner_id": 1},
        headers=internal_headers(),
    )
    assert replay.status_code == 200

    conflict = client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 2, "owner_id": 1},
        headers=internal_headers(),
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "MEDIA_ALREADY_USED"

    avatar = upload(client, purpose="AVATAR").json()
    wrong_purpose = client.post(
        f"/internal/media/{avatar['media_id']}/attach",
        json={"post_id": 1, "owner_id": 1},
        headers=internal_headers(),
    )
    assert wrong_purpose.status_code == 400


def test_detach_and_delete_rules(client):
    body = upload(client).json()
    media_id = body["media_id"]
    client.post(
        f"/internal/media/{media_id}/attach",
        json={"post_id": 1, "owner_id": 1},
        headers=internal_headers(),
    )
    attached_delete = client.delete(f"/api/v1/media/{media_id}", headers=auth_headers(1))
    assert attached_delete.status_code == 409

    detached = client.post(
        f"/internal/media/{media_id}/detach",
        json={"post_id": 1},
        headers=internal_headers(),
    )
    assert detached.status_code == 200
    assert detached.json()["post_id"] is None

    forbidden = client.delete(f"/api/v1/media/{media_id}", headers=auth_headers(2))
    assert forbidden.status_code == 403

    deleted = client.delete(f"/api/v1/media/{media_id}", headers=auth_headers(1))
    assert deleted.status_code == 204
    assert client.get(body["url"], headers=auth_headers(1)).status_code == 404


def test_internal_metadata_requires_token(client):
    body = upload(client).json()
    assert client.get(f"/internal/media/{body['media_id']}").status_code == 403
    metadata = client.get(
        f"/internal/media/{body['media_id']}", headers=internal_headers()
    )
    assert metadata.status_code == 200
    assert metadata.json()["owner_id"] == 1
    assert metadata.json()["purpose"] == "POST"


class RejectingScanner:
    def scan(self, data: bytes) -> None:
        raise AppError("MALWARE_DETECTED", "This file cannot be uploaded.", 422)


class BrokenScanner:
    def scan(self, data: bytes) -> None:
        raise AppError(
            "SCAN_UNAVAILABLE",
            "Uploads cannot be accepted right now. Please retry.",
            503,
        )


def test_malware_scanner_rejection_is_enforced(client):
    original = app.state.scanner
    app.state.scanner = RejectingScanner()
    try:
        response = upload(client)
    finally:
        app.state.scanner = original
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MALWARE_DETECTED"


def test_unavailable_scanner_fails_closed(client):
    original = app.state.scanner
    app.state.scanner = BrokenScanner()
    try:
        response = upload(client)
    finally:
        app.state.scanner = original
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SCAN_UNAVAILABLE"
