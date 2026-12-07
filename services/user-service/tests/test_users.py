from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import OutboxEvent, Profile

from .conftest import auth_headers, internal_headers, upsert_profile


def test_internal_upsert_is_idempotent_and_me_returns_profile(client, db, social):
    first = upsert_profile(client, 1, "maya", "Maya Chen")
    assert first.status_code == 200
    assert first.json()["username"] == "maya"

    second = upsert_profile(client, 1, "maya", "Maya C.")
    assert second.status_code == 200
    assert db.query(Profile).count() == 1

    me = client.get("/api/v1/users/me", headers=auth_headers())
    assert me.status_code == 200
    assert me.json()["display_name"] == "Maya C."
    assert me.json()["is_self"] is True
    assert me.json()["followers_count"] == 0


def test_update_profile_publishes_event_and_validates(client, db, media):
    upsert_profile(client, 1, "maya", "Maya Chen")
    response = client.patch(
        "/api/v1/users/me",
        json={"display_name": "Maya Chen", "bio": "Designing quieter software."},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json()["bio"] == "Designing quieter software."

    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "USER_UPDATED"))
    assert event is not None
    assert event.payload["bio"] == "Designing quieter software."

    too_long = client.patch(
        "/api/v1/users/me",
        json={"bio": "x" * 281},
        headers=auth_headers(),
    )
    assert too_long.status_code == 422


def test_avatar_update_validates_ownership_and_purpose(client, media):
    upsert_profile(client, 1, "maya", "Maya Chen")
    media.items["avatar-1"] = {
        "media_id": "avatar-1",
        "owner_id": 1,
        "purpose": "AVATAR",
        "status": "PENDING",
    }
    response = client.patch(
        "/api/v1/users/me",
        json={"profile_image_id": "avatar-1"},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json()["profile_image_url"] == "/api/v1/media/avatar-1"

    media.items["foreign"] = {
        "media_id": "foreign",
        "owner_id": 2,
        "purpose": "AVATAR",
        "status": "PENDING",
    }
    forbidden = client.patch(
        "/api/v1/users/me",
        json={"profile_image_id": "foreign"},
        headers=auth_headers(),
    )
    assert forbidden.status_code == 403


def test_profile_requires_auth_and_blocked_profile_is_hidden(client, social):
    upsert_profile(client, 1, "maya", "Maya Chen")
    upsert_profile(client, 2, "jonas", "Jonas Reed")
    assert client.get("/api/v1/users/2").status_code == 401

    social.blocked.add(2)
    hidden = client.get("/api/v1/users/2", headers=auth_headers())
    assert hidden.status_code == 404

    social.blocked.clear()
    visible = client.get("/api/v1/users/2", headers=auth_headers())
    assert visible.status_code == 200
    assert visible.json()["username"] == "jonas"


def test_search_filters_blocked_users_and_marks_following(client, social):
    upsert_profile(client, 1, "maya", "Maya Chen")
    upsert_profile(client, 2, "jonas", "Jonas Reed")
    upsert_profile(client, 3, "spam", "Jonas Fan")
    social.following.add(2)
    social.blocked.add(3)

    response = client.get(
        "/api/v1/users/search",
        params={"q": "jonas"},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["username"] for item in items] == ["jonas"]
    assert items[0]["following"] is True


def test_suggestions_exclude_self_followed_and_blocked(client, social):
    for user_id, username in [(1, "maya"), (2, "jonas"), (3, "ravi"), (4, "lena")]:
        upsert_profile(client, user_id, username, username.title())
    social.following.add(2)
    social.blocked.add(3)

    response = client.get("/api/v1/users/suggestions", headers=auth_headers())
    assert response.status_code == 200
    usernames = {item["username"] for item in response.json()["items"]}
    assert "maya" not in usernames
    assert "jonas" not in usernames
    assert "ravi" not in usernames


def test_internal_batch_omits_missing_and_preserves_order(client):
    upsert_profile(client, 1, "maya", "Maya Chen")
    upsert_profile(client, 2, "jonas", "Jonas Reed")
    response = client.post(
        "/internal/profiles/batch",
        json={"user_ids": [2, 99, 1]},
        headers=internal_headers(),
    )
    assert response.status_code == 200
    assert [item["user_id"] for item in response.json()["items"]] == [2, 1]


def test_user_created_event_is_projected_and_deduplicated(client, db):
    event_id = str(uuid.uuid4())
    envelope = {
        "event_id": event_id,
        "event_type": "USER_CREATED",
        "event_version": 1,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "source_service": "auth-service",
        "entity_id": "7",
        "payload": {"user_id": 7, "username": "nadia", "display_name": "Nadia Okafor"},
        "correlation_id": None,
    }
    first = client.post("/internal/events", json=envelope, headers=internal_headers())
    assert first.status_code == 200
    assert first.json()["status"] == "processed"

    duplicate = client.post("/internal/events", json=envelope, headers=internal_headers())
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "duplicate"
    assert db.query(Profile).filter(Profile.user_id == 7).count() == 1


def test_internal_endpoints_require_token(client):
    assert client.get("/internal/profiles/1").status_code == 403
    assert client.post("/internal/profiles/batch", json={"user_ids": [1]}).status_code == 403
