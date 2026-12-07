from __future__ import annotations

from sqlalchemy import select

from app.models import OutboxEvent, Post

from .conftest import auth_headers, create_post, internal_headers


def test_create_post_validates_content_and_requires_auth(client):
    assert client.post("/api/v1/posts", json={"body": "No auth"}).status_code == 401

    empty = create_post(client, body="   ")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    too_long = create_post(client, body="x" * 1001)
    assert too_long.status_code == 422


def test_create_post_is_idempotent(client, db):
    first = create_post(client, body="First thought", key="request-key-0001")
    assert first.status_code == 201
    assert first.json()["body"] == "First thought"
    assert first.json()["status"] == "ACTIVE"

    replay = create_post(client, body="First thought", key="request-key-0001")
    assert replay.status_code == 200
    assert replay.headers["X-Idempotent-Replay"] == "true"
    assert replay.json()["post_id"] == first.json()["post_id"]

    conflict = create_post(client, body="Different text", key="request-key-0001")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    assert db.query(Post).count() == 1
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "POST_CREATED"))
    assert event.payload["post_id"] == first.json()["post_id"]


def test_invalid_idempotency_key_is_rejected(client):
    headers = {**auth_headers(), "Idempotency-Key": "bad key!"}
    response = client.post("/api/v1/posts", json={"body": "Hello"}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_IDEMPOTENCY_KEY"


def test_media_ownership_purpose_and_single_use(client, media):
    media.add("post-media-1", owner_id=1, purpose="POST")
    created = client.post(
        "/api/v1/posts",
        json={"body": "With image", "media_id": "post-media-1"},
        headers=auth_headers(1),
    )
    assert created.status_code == 201
    assert created.json()["media_url"] == "/api/v1/media/post-media-1"
    assert media.attached[0][0] == "post-media-1"

    media.add("foreign-media", owner_id=2, purpose="POST")
    forbidden = client.post(
        "/api/v1/posts",
        json={"body": "Stolen image", "media_id": "foreign-media"},
        headers=auth_headers(1),
    )
    assert forbidden.status_code == 403

    media.add("avatar-media", owner_id=1, purpose="AVATAR")
    wrong_purpose = client.post(
        "/api/v1/posts",
        json={"body": "Avatar", "media_id": "avatar-media"},
        headers=auth_headers(1),
    )
    assert wrong_purpose.status_code == 400

    media.add("used-media", owner_id=1, purpose="POST", post_id=99)
    already_used = client.post(
        "/api/v1/posts",
        json={"body": "Reuse", "media_id": "used-media"},
        headers=auth_headers(1),
    )
    assert already_used.status_code == 409
    assert already_used.json()["error"]["code"] == "MEDIA_ALREADY_USED"


def test_update_and_delete_enforce_ownership_and_emit_events(client, db):
    created = create_post(client, body="Original", user_id=1)
    post_id = created.json()["post_id"]

    foreign = client.patch(
        f"/api/v1/posts/{post_id}",
        json={"body": "Hijacked"},
        headers=auth_headers(2),
    )
    assert foreign.status_code == 403

    updated = client.patch(
        f"/api/v1/posts/{post_id}",
        json={"body": "Revised"},
        headers=auth_headers(1),
    )
    assert updated.status_code == 200
    assert updated.json()["body"] == "Revised"

    emptied = client.patch(
        f"/api/v1/posts/{post_id}",
        json={"body": "   "},
        headers=auth_headers(1),
    )
    assert emptied.status_code == 422

    deleted = client.delete(f"/api/v1/posts/{post_id}", headers=auth_headers(1))
    assert deleted.status_code == 204

    again = client.delete(f"/api/v1/posts/{post_id}", headers=auth_headers(1))
    assert again.status_code == 204

    missing = client.get(f"/api/v1/posts/{post_id}", headers=auth_headers(1))
    assert missing.status_code == 404

    event_types = db.scalars(select(OutboxEvent.event_type)).all()
    assert "POST_UPDATED" in event_types
    assert "POST_DELETED" in event_types


def test_visibility_respects_status_and_blocks(client, social):
    post = create_post(client, body="Visible post", user_id=2).json()

    visible = client.post(
        "/internal/posts/visibility",
        json={"post_id": post["post_id"], "viewer_id": 1},
        headers=internal_headers(),
    )
    assert visible.status_code == 200
    assert visible.json()["visible"] is True

    social.blocked[1] = {2}
    blocked = client.post(
        "/internal/posts/visibility",
        json={"post_id": post["post_id"], "viewer_id": 1},
        headers=internal_headers(),
    )
    assert blocked.json() == {"visible": False, "reason": "BLOCKED", "post": None}

    author_view = client.post(
        "/internal/posts/visibility",
        json={"post_id": post["post_id"], "viewer_id": 2},
        headers=internal_headers(),
    )
    assert author_view.json()["visible"] is True

    missing = client.post(
        "/internal/posts/visibility",
        json={"post_id": 9999, "viewer_id": 1},
        headers=internal_headers(),
    )
    assert missing.json()["visible"] is False
    assert missing.json()["reason"] == "NOT_FOUND"


def test_batch_visibility_filters_blocked_and_missing(client, social):
    first = create_post(client, body="One", user_id=2).json()
    second = create_post(client, body="Two", user_id=3).json()
    social.blocked[1] = {3}

    response = client.post(
        "/internal/posts/visibility/batch",
        json={"post_ids": [first["post_id"], second["post_id"], 9999], "viewer_id": 1},
        headers=internal_headers(),
    )
    assert response.status_code == 200
    assert [item["post_id"] for item in response.json()["items"]] == [first["post_id"]]


def test_moderation_status_transitions_and_events(client, db):
    post_id = create_post(client, body="Needs review", user_id=2).json()["post_id"]

    hidden = client.post(
        f"/internal/posts/{post_id}/status",
        json={"status": "HIDDEN", "actor_id": 99, "reason": "Harassment"},
        headers=internal_headers(),
    )
    assert hidden.status_code == 200
    assert hidden.json()["status"] == "HIDDEN"

    idempotent = client.post(
        f"/internal/posts/{post_id}/status",
        json={"status": "HIDDEN", "actor_id": 99, "reason": "Harassment"},
        headers=internal_headers(),
    )
    assert idempotent.status_code == 200
    assert idempotent.json()["status"] == "HIDDEN"

    restored = client.post(
        f"/internal/posts/{post_id}/status",
        json={"status": "ACTIVE", "actor_id": 99, "reason": "Appeal accepted"},
        headers=internal_headers(),
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "ACTIVE"

    noop = client.post(
        f"/internal/posts/{post_id}/status",
        json={"status": "ACTIVE", "actor_id": 99, "reason": "Noop"},
        headers=internal_headers(),
    )
    assert noop.status_code == 200
    assert noop.json()["status"] == "ACTIVE"

    client.delete(f"/api/v1/posts/{post_id}", headers=auth_headers(2))
    deleted = client.post(
        f"/internal/posts/{post_id}/status",
        json={"status": "HIDDEN", "actor_id": 99, "reason": "Too late"},
        headers=internal_headers(),
    )
    assert deleted.status_code == 409
    assert deleted.json()["error"]["code"] == "POST_DELETED"

    event_types = db.scalars(select(OutboxEvent.event_type)).all()
    assert "POST_HIDDEN" in event_types
    assert "POST_RESTORED" in event_types


def test_cursor_pagination_is_stable_for_profile_posts(client):
    for index in range(5):
        create_post(client, body=f"Post {index}", user_id=1)

    page_one = client.get(
        "/api/v1/users/1/posts", params={"limit": 2}, headers=auth_headers(1)
    )
    assert page_one.status_code == 200
    body = page_one.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]

    page_two = client.get(
        "/api/v1/users/1/posts",
        params={"limit": 2, "cursor": body["next_cursor"]},
        headers=auth_headers(1),
    )
    assert page_two.status_code == 200
    seen = [item["post_id"] for item in body["items"]]
    seen += [item["post_id"] for item in page_two.json()["items"]]
    assert len(seen) == 4
    assert len(set(seen)) == 4


def test_internal_candidates_filters_authors_and_blocks(client, social):
    mine = create_post(client, body="Mine", user_id=1).json()
    followed = create_post(client, body="Followed", user_id=2).json()
    blocked_post = create_post(client, body="Blocked", user_id=3).json()
    social.blocked[1] = {3}

    response = client.get(
        "/internal/posts/candidates",
        params={"viewer_id": 1, "author_ids": "1,2,3", "limit": 10},
        headers=internal_headers(),
    )
    assert response.status_code == 200
    ids = {item["post_id"] for item in response.json()["items"]}
    assert ids == {mine["post_id"], followed["post_id"]}
    assert blocked_post["post_id"] not in ids

    bad = client.get(
        "/internal/posts/candidates",
        params={"viewer_id": 1, "author_ids": "1,abc"},
        headers=internal_headers(),
    )
    assert bad.status_code == 422


def test_internal_endpoints_require_service_token(client):
    assert client.post("/internal/posts/visibility", json={"post_id": 1, "viewer_id": 1}).status_code == 403
    assert client.get("/internal/posts/candidates?viewer_id=1&author_ids=1").status_code == 403
    assert client.post("/internal/posts/1/status", json={"status": "HIDDEN", "actor_id": 1, "reason": "test"}).status_code == 403
