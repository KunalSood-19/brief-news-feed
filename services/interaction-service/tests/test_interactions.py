from __future__ import annotations

from sqlalchemy import select

from app.models import Comment, Like, OutboxEvent

from .conftest import auth_headers, event_envelope, internal_headers


def test_interactions_require_authentication(client):
    assert client.put("/api/v1/posts/1/like").status_code == 401
    assert client.get("/api/v1/posts/1/comments").status_code == 401
    assert client.post("/api/v1/posts/1/comments", json={"body": "Hi"}).status_code == 401


def test_like_is_idempotent_and_emits_one_event(client, db):
    first = client.put("/api/v1/posts/1/like", headers=auth_headers(1))
    assert first.status_code == 200
    assert first.json() == {"liked": True, "changed": True, "likes_count": 1}

    duplicate = client.put("/api/v1/posts/1/like", headers=auth_headers(1))
    assert duplicate.json() == {"liked": True, "changed": False, "likes_count": 1}

    second_user = client.put("/api/v1/posts/1/like", headers=auth_headers(2))
    assert second_user.json()["likes_count"] == 2

    events = db.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "POST_LIKED")).all()
    assert len(events) == 2

    unlike = client.delete("/api/v1/posts/1/like", headers=auth_headers(1))
    assert unlike.json() == {"liked": False, "changed": True, "likes_count": 1}
    again = client.delete("/api/v1/posts/1/like", headers=auth_headers(1))
    assert again.json() == {"liked": False, "changed": False, "likes_count": 1}


def test_like_hidden_post_is_not_found(client, posts):
    posts.visible.discard(2)
    response = client.put("/api/v1/posts/2/like", headers=auth_headers(1))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "POST_NOT_FOUND"


def test_comment_create_list_and_pagination(client, db):
    for index in range(3):
        created = client.post(
            "/api/v1/posts/1/comments",
            json={"body": f"Comment {index}"},
            headers=auth_headers(1),
        )
        assert created.status_code == 201
        assert created.json()["author"]["username"] == "user1"

    page_one = client.get(
        "/api/v1/posts/1/comments",
        params={"limit": 2},
        headers=auth_headers(1),
    )
    assert page_one.status_code == 200
    body = page_one.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]

    page_two = client.get(
        "/api/v1/posts/1/comments",
        params={"limit": 2, "cursor": body["next_cursor"]},
        headers=auth_headers(1),
    )
    seen = [item["comment_id"] for item in body["items"]]
    seen += [item["comment_id"] for item in page_two.json()["items"]]
    assert len(seen) == 3
    assert len(set(seen)) == 3

    summary = client.get(
        "/api/v1/posts/1/interactions", headers=auth_headers(1)
    )
    assert summary.json()["comments_count"] == 3


def test_empty_comment_is_rejected(client):
    response = client.post(
        "/api/v1/posts/1/comments",
        json={"body": "   "},
        headers=auth_headers(1),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_comment_delete_enforces_ownership_and_moderator_override(client, db):
    created = client.post(
        "/api/v1/posts/1/comments",
        json={"body": "Delete me"},
        headers=auth_headers(1),
    ).json()
    comment_id = created["comment_id"]

    forbidden = client.delete(
        f"/api/v1/comments/{comment_id}", headers=auth_headers(2)
    )
    assert forbidden.status_code == 403

    moderator = client.delete(
        f"/api/v1/comments/{comment_id}", headers=auth_headers(9, role="MODERATOR")
    )
    assert moderator.status_code == 204

    db.expire_all()
    comment = db.get(Comment, comment_id)
    assert comment.status == "DELETED"

    missing = client.delete(
        f"/api/v1/comments/{comment_id}", headers=auth_headers(1)
    )
    assert missing.status_code == 404

    events = db.scalars(
        select(OutboxEvent).where(OutboxEvent.event_type == "COMMENT_DELETED")
    ).all()
    assert events[0].payload["actor_id"] == 9


def test_summaries_are_batched_and_viewer_aware(client):
    client.put("/api/v1/posts/1/like", headers=auth_headers(1))
    client.put("/api/v1/posts/1/like", headers=auth_headers(2))
    client.put("/api/v1/posts/2/like", headers=auth_headers(2))
    client.post(
        "/api/v1/posts/1/comments", json={"body": "One"}, headers=auth_headers(1)
    )

    response = client.post(
        "/internal/interactions/summaries",
        json={"post_ids": [1, 2, 3], "viewer_id": 1},
        headers=internal_headers(),
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert items["1"] == {"likes_count": 2, "comments_count": 1, "liked_by_me": True}
    assert items["2"] == {"likes_count": 1, "comments_count": 0, "liked_by_me": False}
    assert items["3"] == {"likes_count": 0, "comments_count": 0, "liked_by_me": False}


def test_post_deleted_event_cleans_likes_and_comments(client, db):
    client.put("/api/v1/posts/1/like", headers=auth_headers(1))
    client.post(
        "/api/v1/posts/1/comments", json={"body": "Gone soon"}, headers=auth_headers(1)
    )
    db.expire_all()
    assert db.scalars(select(Like)).all()
    assert db.scalars(select(Comment)).all()

    response = client.post(
        "/internal/events",
        json=event_envelope("POST_DELETED", {"post_id": 1}, entity_id=1),
        headers=internal_headers(),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "processed"

    db.expire_all()
    assert db.scalars(select(Like)).all() == []
    comment = db.scalar(select(Comment))
    assert comment.status == "DELETED"


def test_visibility_failure_returns_503(client, posts):
    posts.fail = True
    response = client.get("/api/v1/posts/1/comments", headers=auth_headers(1))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"


def test_internal_endpoints_require_token(client):
    assert client.post(
        "/internal/interactions/summaries", json={"post_ids": [1], "viewer_id": 1}
    ).status_code == 403
    assert client.get("/internal/interactions/posts/1/counts").status_code == 403
