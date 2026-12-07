from __future__ import annotations

from sqlalchemy import select

from app.models import Block, Follow, OutboxEvent

from .conftest import auth_headers, internal_headers


def test_follow_is_idempotent_and_rejects_self(client):
    response = client.put("/api/v1/follows/2", headers=auth_headers(1))
    assert response.status_code == 200
    assert response.json() == {"following": True, "changed": True}

    duplicate = client.put("/api/v1/follows/2", headers=auth_headers(1))
    assert duplicate.json() == {"following": True, "changed": False}

    self_follow = client.put("/api/v1/follows/1", headers=auth_headers(1))
    assert self_follow.status_code == 400
    assert self_follow.json()["error"]["code"] == "SELF_FOLLOW"

    missing = client.put("/api/v1/follows/99", headers=auth_headers(1))
    assert missing.status_code == 404


def test_follow_events_and_unfollow(client, db):
    client.put("/api/v1/follows/2", headers=auth_headers(1))
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "USER_FOLLOWED"))
    assert event.payload == {"follower_id": 1, "followed_id": 2}

    removed = client.delete("/api/v1/follows/2", headers=auth_headers(1))
    assert removed.json() == {"following": False, "changed": True}
    again = client.delete("/api/v1/follows/2", headers=auth_headers(1))
    assert again.json() == {"following": False, "changed": False}


def test_block_severs_follows_both_ways_and_blocks_following(client, db):
    client.put("/api/v1/follows/2", headers=auth_headers(1))
    client.put("/api/v1/follows/1", headers=auth_headers(2))

    blocked = client.put("/api/v1/blocks/2", headers=auth_headers(1))
    assert blocked.status_code == 200
    assert blocked.json()["blocked"] is True

    db.expire_all()
    assert db.scalars(select(Follow)).all() == []
    assert db.get(Block, (1, 2)) is not None

    status = client.get("/api/v1/follows/2", headers=auth_headers(1)).json()
    assert status["blocked_by_me"] is True
    assert status["following"] is False

    reverse = client.get("/api/v1/follows/1", headers=auth_headers(2)).json()
    assert reverse["blocked_me"] is True

    cannot_follow = client.put("/api/v1/follows/2", headers=auth_headers(1))
    assert cannot_follow.status_code == 409
    assert cannot_follow.json()["error"]["code"] == "BLOCKED_RELATIONSHIP"

    events = db.scalars(select(OutboxEvent.event_type)).all()
    assert "USER_BLOCKED" in events
    assert events.count("USER_UNFOLLOWED") >= 2

    unblocked = client.delete("/api/v1/blocks/2", headers=auth_headers(1))
    assert unblocked.json()["changed"] is True


def test_block_self_is_rejected(client):
    response = client.put("/api/v1/blocks/1", headers=auth_headers(1))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SELF_BLOCK"


def test_followers_and_following_pagination(client):
    for follower in (2, 3, 4, 5):
        client.put(f"/api/v1/follows/1", headers=auth_headers(follower))
    client.put("/api/v1/follows/2", headers=auth_headers(1))

    page_one = client.get(
        "/api/v1/users/1/followers",
        params={"limit": 2},
        headers=auth_headers(1),
    )
    assert page_one.status_code == 200
    body = page_one.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]

    page_two = client.get(
        "/api/v1/users/1/followers",
        params={"limit": 2, "cursor": body["next_cursor"]},
        headers=auth_headers(1),
    )
    assert page_two.status_code == 200
    ids = {item["user"]["user_id"] for item in body["items"]}
    ids |= {item["user"]["user_id"] for item in page_two.json()["items"]}
    assert ids == {2, 3, 4, 5}

    following = client.get(
        "/api/v1/users/1/following",
        headers=auth_headers(1),
    )
    assert following.status_code == 200
    assert [item["user"]["user_id"] for item in following.json()["items"]] == [2]


def test_followers_hide_blocked_users_and_blocked_profile(client):
    client.put("/api/v1/follows/1", headers=auth_headers(2))
    client.put("/api/v1/follows/1", headers=auth_headers(3))
    client.put("/api/v1/blocks/3", headers=auth_headers(1))

    followers = client.get("/api/v1/users/1/followers", headers=auth_headers(1))
    assert followers.status_code == 200
    assert [item["user"]["user_id"] for item in followers.json()["items"]] == [2]

    hidden = client.get("/api/v1/users/3/followers", headers=auth_headers(1))
    assert hidden.status_code == 404


def test_batch_status_and_counts(client):
    client.put("/api/v1/follows/2", headers=auth_headers(1))
    client.put("/api/v1/follows/1", headers=auth_headers(3))
    client.put("/api/v1/blocks/4", headers=auth_headers(1))

    response = client.post(
        "/internal/relationships/batch",
        json={"viewer_id": 1, "user_ids": [2, 3, 4]},
        headers=internal_headers(),
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert items["2"]["following"] is True
    assert items["3"]["followed_by"] is True
    assert items["4"]["blocked_by_me"] is True

    counts = client.get("/internal/users/1/counts", headers=internal_headers())
    assert counts.json() == {"followers_count": 1, "following_count": 1}

    following_ids = client.get(
        "/internal/follows/1/following-ids", headers=internal_headers()
    )
    assert following_ids.json()["user_ids"] == [2]

    blocked_ids = client.get("/internal/blocks/1/ids", headers=internal_headers())
    assert blocked_ids.json()["user_ids"] == [4]


def test_block_check_is_bidirectional(client):
    client.put("/api/v1/blocks/4", headers=auth_headers(1))
    forward = client.get(
        "/internal/blocks/check",
        params={"user_a": 1, "user_b": 4},
        headers=internal_headers(),
    )
    reverse = client.get(
        "/internal/blocks/check",
        params={"user_a": 4, "user_b": 1},
        headers=internal_headers(),
    )
    assert forward.json()["blocked"] is True
    assert reverse.json()["blocked"] is True


def test_internal_endpoints_require_service_token(client):
    assert client.get("/internal/follows/1/following-ids").status_code == 403
    assert client.get("/internal/users/1/counts").status_code == 403
    assert client.get("/internal/blocks/check?user_a=1&user_b=2").status_code == 403
