from __future__ import annotations

from sqlalchemy import select

from app.models import ModerationAction, OutboxEvent, Report

from .conftest import auth_headers, event_envelope, internal_headers, moderator_headers


def _report(client, user_id: int = 1, post_id: int = 1, reason: str = "SPAM"):
    return client.post(
        "/api/v1/reports",
        json={"post_id": post_id, "reason": reason, "details": "Looks automated"},
        headers=auth_headers(user_id),
    )


def test_report_creation_snapshots_post_and_is_idempotent(client, db):
    first = _report(client)
    assert first.status_code == 201
    body = first.json()
    assert body["status"] == "PENDING"
    assert body["post"]["post_id"] == 1
    assert body["post"]["body"] == "A perfectly ordinary post"
    assert body["reporter"]["username"] == "user1"

    duplicate = _report(client)
    assert duplicate.status_code == 200
    assert duplicate.headers["X-Idempotent-Replay"] == "true"
    assert duplicate.json()["report_id"] == body["report_id"]
    assert db.query(Report).count() == 1

    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "REPORT_CREATED"))
    assert event.payload["post_id"] == 1


def test_report_requires_visible_post_and_valid_reason(client):
    hidden = _report(client, post_id=2)
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "POST_NOT_FOUND"

    missing = _report(client, post_id=99)
    assert missing.status_code == 404

    invalid = client.post(
        "/api/v1/reports",
        json={"post_id": 1, "reason": "NOT_A_REASON"},
        headers=auth_headers(1),
    )
    assert invalid.status_code == 422

    unauthenticated = client.post(
        "/api/v1/reports", json={"post_id": 1, "reason": "SPAM"}
    )
    assert unauthenticated.status_code == 401


def test_moderation_queue_requires_moderator_and_hydrates_reporter(client, users):
    _report(client, user_id=1)
    _report(client, user_id=2)

    forbidden = client.get("/api/v1/moderation/reports", headers=auth_headers(1))
    assert forbidden.status_code == 403

    queue = client.get("/api/v1/moderation/reports", headers=moderator_headers())
    assert queue.status_code == 200
    body = queue.json()
    assert len(body["items"]) == 2
    assert body["items"][0]["reporter"]["username"] == "user2"
    assert body["items"][1]["reporter"]["username"] == "user1"

    users.fail = True
    degraded = client.get("/api/v1/moderation/reports", headers=moderator_headers())
    assert degraded.status_code == 200
    assert degraded.json()["items"][0]["reporter"]["display_name"] == "Unavailable profile"


def test_resolve_report_hides_post_and_records_audit(client, db, posts):
    report_id = _report(client).json()["report_id"]

    resolved = client.post(
        f"/api/v1/moderation/reports/{report_id}/resolve",
        json={"action": "HIDE", "reason": "Confirmed spam"},
        headers=moderator_headers(),
    )
    assert resolved.status_code == 200
    body = resolved.json()
    assert body["status"] == "RESOLVED"
    assert body["resolution"] == "HIDE"
    assert body["resolved_by"] == 9
    assert posts.posts[1]["status"] == "HIDDEN"
    assert posts.status_calls == [(1, "HIDDEN", 9, "Confirmed spam")]

    action = db.scalar(select(ModerationAction))
    assert action.action == "HIDE"
    assert action.report_id == report_id

    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "REPORT_RESOLVED"))
    assert event.payload["action"] == "HIDE"

    again = client.post(
        f"/api/v1/moderation/reports/{report_id}/resolve",
        json={"action": "DISMISS", "reason": "Too late"},
        headers=moderator_headers(),
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "REPORT_ALREADY_RESOLVED"


def test_dismiss_and_restore_actions(client, posts):
    dismiss_id = _report(client).json()["report_id"]
    dismissed = client.post(
        f"/api/v1/moderation/reports/{dismiss_id}/resolve",
        json={"action": "DISMISS", "reason": "Not a violation"},
        headers=moderator_headers(),
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "DISMISSED"
    assert posts.status_calls == []

    posts.posts[2]["status"] = "ACTIVE"
    report_id = _report(client, post_id=2).json()["report_id"]
    posts.posts[2]["status"] = "HIDDEN"
    restored = client.post(
        f"/api/v1/moderation/reports/{report_id}/resolve",
        json={"action": "RESTORE", "reason": "Appeal accepted"},
        headers=moderator_headers(),
    )
    assert restored.status_code == 200
    assert restored.json()["resolution"] == "RESTORE"
    assert posts.posts[2]["status"] == "ACTIVE"


def test_post_service_failure_leaves_report_pending(client, db, posts):
    report_id = _report(client).json()["report_id"]
    posts.fail_status = True

    response = client.post(
        f"/api/v1/moderation/reports/{report_id}/resolve",
        json={"action": "HIDE", "reason": "Confirmed"},
        headers=moderator_headers(),
    )
    assert response.status_code == 503
    db.expire_all()
    assert db.get(Report, report_id).status == "PENDING"
    assert db.scalars(select(ModerationAction)).all() == []


def test_direct_hide_restore_and_action_audit(client, db, posts):
    forbidden = client.post(
        "/api/v1/moderation/posts/1/hide",
        json={"reason": "Spam"},
        headers=auth_headers(1),
    )
    assert forbidden.status_code == 403

    hidden = client.post(
        "/api/v1/moderation/posts/1/hide",
        json={"reason": "Spam wave"},
        headers=moderator_headers(),
    )
    assert hidden.status_code == 200
    assert hidden.json()["action"] == "HIDE"
    assert posts.posts[1]["status"] == "HIDDEN"

    restored = client.post(
        "/api/v1/moderation/posts/1/restore",
        json={"reason": "Mistake"},
        headers=moderator_headers(),
    )
    assert restored.status_code == 200
    assert posts.posts[1]["status"] == "ACTIVE"

    missing = client.post(
        "/api/v1/moderation/posts/99/hide",
        json={"reason": "Spam"},
        headers=moderator_headers(),
    )
    assert missing.status_code == 404

    actions = client.get("/api/v1/moderation/actions", headers=moderator_headers())
    assert actions.status_code == 200
    assert [item["action"] for item in actions.json()["items"]] == ["RESTORE", "HIDE"]
    assert actions.json()["items"][0]["actor"]["username"] == "user9"

    assert db.query(ModerationAction).count() == 2


def test_post_deleted_event_dismisses_pending_reports(client, db):
    report_id = _report(client).json()["report_id"]

    response = client.post(
        "/internal/events",
        json=event_envelope("POST_DELETED", {"post_id": 1}, entity_id=1),
        headers=internal_headers(),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "processed"

    db.expire_all()
    report = db.get(Report, report_id)
    assert report.status == "DISMISSED"
    assert report.resolution == "POST_DELETED"


def test_report_queue_pagination(client):
    for user_id in range(1, 6):
        _report(client, user_id=user_id)

    first = client.get(
        "/api/v1/moderation/reports",
        params={"limit": 2},
        headers=moderator_headers(),
    )
    assert first.status_code == 200
    assert len(first.json()["items"]) == 2
    assert first.json()["next_cursor"]

    second = client.get(
        "/api/v1/moderation/reports",
        params={"limit": 2, "cursor": first.json()["next_cursor"]},
        headers=moderator_headers(),
    )
    seen = [item["report_id"] for item in first.json()["items"]]
    seen += [item["report_id"] for item in second.json()["items"]]
    assert len(seen) == 4
    assert len(set(seen)) == 4
