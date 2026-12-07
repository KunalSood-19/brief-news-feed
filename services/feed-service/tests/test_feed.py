from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.models import FollowingProjection, ProjectionState
from brief_common.models import utcnow

from .conftest import auth_headers, event_envelope, internal_headers


def _seed_people(users, social, interactions=None):
    for user_id in range(1, 6):
        users.add(user_id, f"user{user_id}")
    social.following[1] = {2, 3}
    if interactions is not None:
        interactions.summaries_map[1] = {
            "likes_count": 4,
            "comments_count": 2,
            "liked_by_me": True,
        }


def test_home_feed_requires_authentication(client):
    response = client.get("/api/v1/feed/home")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_home_feed_contains_self_and_following_with_hydration(
    client, social, posts, users, interactions
):
    _seed_people(users, social, interactions)
    own = posts.add(1, "My own post")
    followed = posts.add(2, "A followed post")
    other_followed = posts.add(3, "Another followed post")
    posts.add(4, "Not followed")

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    body = response.json()
    assert [item["post_id"] for item in body["items"]] == [
        other_followed["post_id"],
        followed["post_id"],
        own["post_id"],
    ]
    assert body["items"][-1]["is_own"] is True
    assert body["items"][0]["author"]["username"] == "user3"
    assert body["items"][-1]["interactions"] == {
        "likes_count": 4,
        "comments_count": 2,
        "liked_by_me": True,
    }
    assert body["cache_hit"] is False


def test_home_feed_cursor_pagination_is_stable(client, social, posts, users):
    _seed_people(users, social)
    for index in range(5):
        posts.add(2, f"Post {index}")

    first = client.get(
        "/api/v1/feed/home", params={"limit": 2}, headers=auth_headers(1)
    )
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"]

    second = client.get(
        "/api/v1/feed/home",
        params={"limit": 2, "cursor": first_body["next_cursor"]},
        headers=auth_headers(1),
    )
    assert second.status_code == 200
    second_body = second.json()
    seen = [item["post_id"] for item in first_body["items"]]
    seen += [item["post_id"] for item in second_body["items"]]
    assert len(seen) == 4
    assert len(set(seen)) == 4


def test_visibility_is_revalidated_and_failures_close_the_feed(
    client, social, posts, users
):
    _seed_people(users, social)
    visible = posts.add(2, "Visible")
    hidden = posts.add(2, "Hidden")
    posts.hidden.add(hidden["post_id"])

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["post_id"] for item in response.json()["items"]] == [visible["post_id"]]

    posts.fail_visibility = True
    failed = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"


def test_first_page_cache_hit_still_revalidates_visibility(
    client, social, posts, users, cache
):
    _seed_people(users, social)
    first = posts.add(2, "First")
    second = posts.add(2, "Second")
    posts.add(2, "Third")

    cache.set_first_page(
        1, 20, [second["post_id"], first["post_id"]], None
    )
    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    body = response.json()
    assert body["cache_hit"] is True
    assert [item["post_id"] for item in body["items"]] == [
        second["post_id"],
        first["post_id"],
    ]
    assert posts.candidates_calls == 0
    assert posts.visibility_calls == 1

    posts.hidden.add(first["post_id"])
    revalidated = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert revalidated.status_code == 200
    assert [item["post_id"] for item in revalidated.json()["items"]] == [
        second["post_id"]
    ]


def test_redis_failure_falls_back_to_sql_candidates(client, social, posts, users, cache):
    _seed_people(users, social)
    posts.add(2, "Fallback post")
    cache.reset(None)

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    assert response.json()["cache_hit"] is False
    assert posts.candidates_calls == 1


def test_author_and_interaction_failures_degrade_gracefully(
    client, social, posts, users, interactions
):
    _seed_people(users, social)
    posts.add(2, "Degraded post")
    users.fail = True
    interactions.fail = True

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["author"]["display_name"] == "Unavailable profile"
    assert item["interactions"] == {
        "likes_count": 0,
        "comments_count": 0,
        "liked_by_me": False,
    }


def test_follow_and_unfollow_events_update_projection_and_cache(
    client, db, cache
):
    cache.set_first_page(1, 20, [1], None)
    assert cache.client.keys("brief:feed:v1:1:*")

    followed = client.post(
        "/internal/events",
        json=event_envelope(
            "USER_FOLLOWED", {"follower_id": 1, "followed_id": 2}, entity_id=2
        ),
        headers=internal_headers(),
    )
    assert followed.status_code == 200
    assert followed.json()["status"] == "processed"
    assert db.get(FollowingProjection, (1, 2)) is not None
    assert not cache.client.keys("brief:feed:v1:1:*")

    duplicate = client.post(
        "/internal/events",
        json={
            **event_envelope(
                "USER_FOLLOWED", {"follower_id": 1, "followed_id": 2}, entity_id=2
            )
        },
        headers=internal_headers(),
    )
    assert duplicate.json()["status"] == "processed"

    unfollowed = client.post(
        "/internal/events",
        json=event_envelope(
            "USER_UNFOLLOWED", {"follower_id": 1, "followed_id": 2}, entity_id=2
        ),
        headers=internal_headers(),
    )
    assert unfollowed.status_code == 200
    db.expire_all()
    assert db.get(FollowingProjection, (1, 2)) is None


def test_block_event_removes_follows_both_ways(client, db):
    db.add(FollowingProjection(user_id=1, followed_id=2))
    db.add(FollowingProjection(user_id=2, followed_id=1))
    db.commit()

    response = client.post(
        "/internal/events",
        json=event_envelope(
            "USER_BLOCKED", {"blocker_id": 1, "blocked_id": 2}, entity_id=2
        ),
        headers=internal_headers(),
    )
    assert response.status_code == 200
    db.expire_all()
    assert db.scalars(select(FollowingProjection)).all() == []


def test_post_created_event_invalidates_author_and_follower_caches(
    client, db, cache
):
    db.add(FollowingProjection(user_id=1, followed_id=2))
    db.commit()
    cache.set_first_page(1, 20, [10], None)
    cache.set_first_page(2, 20, [10], None)

    response = client.post(
        "/internal/events",
        json=event_envelope(
            "POST_CREATED", {"post_id": 10, "author_id": 2}, entity_id=10
        ),
        headers=internal_headers(),
    )
    assert response.status_code == 200
    assert not cache.client.keys("brief:feed:v1:1:*")
    assert not cache.client.keys("brief:feed:v1:2:*")


def test_projection_refreshes_from_social_graph_when_missing(
    client, db, social, posts, users
):
    _seed_people(users, social)
    posts.add(2, "Projected post")

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["post_id"] for item in response.json()["items"]] == [1]
    assert db.get(FollowingProjection, (1, 2)) is not None
    assert db.get(FollowingProjection, (1, 3)) is not None
    assert db.get(ProjectionState, 1) is not None
    assert social.calls == 1


def test_projection_fallback_when_social_graph_is_unavailable(
    client, db, social, posts, users
):
    _seed_people(users, social)
    posts.add(2, "Still visible")
    db.add(FollowingProjection(user_id=1, followed_id=2))
    db.add(
        ProjectionState(
            user_id=1,
            synced_at=utcnow() - timedelta(hours=1),
        )
    )
    db.commit()
    social.fail = True

    response = client.get("/api/v1/feed/home", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["post_id"] for item in response.json()["items"]] == [1]


def test_internal_events_require_service_token(client):
    response = client.post(
        "/internal/events",
        json=event_envelope("USER_FOLLOWED", {"follower_id": 1, "followed_id": 2}),
    )
    assert response.status_code == 403
