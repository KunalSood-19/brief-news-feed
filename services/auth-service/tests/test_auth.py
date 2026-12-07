from __future__ import annotations

import re

import jwt
from sqlalchemy import select

from app import router as auth_router
from app.config import settings
from app.mailer import send_email
from app.models import AuthUser, EmailToken, OutboxEvent, RefreshToken

from .conftest import csrf, register, register_payload


def test_register_creates_user_profile_and_event(client, users, db):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["username"] == "maya"
    assert body["user"]["role"] == "USER"
    assert client.cookies.get(settings.refresh_cookie_name)

    user = db.scalar(select(AuthUser).where(AuthUser.username == "maya"))
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert "CorrectHorse42" not in user.password_hash

    assert users.calls == [(user.user_id, "maya", "Maya Chen")]
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "USER_CREATED"))
    assert event is not None
    assert event.payload["username"] == "maya"
    assert event.published_at is None


def test_register_rejects_duplicate_email_and_username(client):
    assert register(client).status_code == 201
    duplicate_email = register(client, username="other", email="maya@example.com")
    assert duplicate_email.status_code == 409
    assert duplicate_email.json()["error"]["code"] == "EMAIL_TAKEN"

    duplicate_username = register(client, username="maya", email="other@example.com")
    assert duplicate_username.status_code == 409
    assert duplicate_username.json()["error"]["code"] == "USERNAME_TAKEN"


def test_register_validates_weak_password(client):
    response = register(client, password="password")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_success_and_failure(client):
    register(client)
    good = client.post(
        "/api/v1/auth/login",
        json={"identifier": "MAYA@example.com", "password": "CorrectHorse42"},
    )
    assert good.status_code == 200
    assert good.json()["access_token"]

    bad = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "WrongPassword42"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_access_token_has_expected_claims(client):
    register(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    token = response.json()["access_token"]
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )
    assert claims["sub"] == "1"
    assert claims["role"] == "USER"
    assert claims["type"] == "access"


def test_refresh_rotates_and_detects_reuse(client, db):
    register(client)
    old_cookie = client.cookies.get(settings.refresh_cookie_name)
    assert old_cookie

    refreshed = client.post("/api/v1/auth/refresh", headers=csrf())
    assert refreshed.status_code == 200
    new_cookie = client.cookies.get(settings.refresh_cookie_name)
    assert new_cookie and new_cookie != old_cookie

    tokens = db.scalars(select(RefreshToken).order_by(RefreshToken.token_id)).all()
    assert len(tokens) == 2
    assert tokens[0].revoked_at is not None
    assert tokens[0].replaced_by_token_hash

    # Replay the rotated token: all active sessions must be revoked.
    client.cookies.clear()
    replay = client.post(
        "/api/v1/auth/refresh",
        headers={**csrf(), "Cookie": f"{settings.refresh_cookie_name}={old_cookie}"},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "REFRESH_TOKEN_REUSE"

    db.expire_all()
    tokens = db.scalars(select(RefreshToken)).all()
    assert all(token.revoked_at is not None for token in tokens)


def test_refresh_requires_csrf_header(client):
    register(client)
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_REQUIRED"


def test_logout_revokes_refresh_token(client, db):
    register(client)
    response = client.post("/api/v1/auth/logout", headers=csrf())
    assert response.status_code == 204
    assert not client.cookies.get(settings.refresh_cookie_name)
    token = db.scalar(select(RefreshToken))
    assert token.revoked_at is not None

    retry = client.post("/api/v1/auth/refresh", headers=csrf())
    assert retry.status_code == 401


def test_me_requires_authentication(client):
    assert client.get("/api/v1/auth/me").status_code == 401

    register(client)
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    token = login.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "maya@example.com"


def test_sessions_list_and_revoke(client):
    register(client)
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    rows = sessions.json()
    assert len(rows) == 2
    assert any(row["current"] for row in rows)

    other = next(row for row in rows if not row["current"])
    revoked = client.delete(f"/api/v1/auth/sessions/{other['token_id']}", headers=headers)
    assert revoked.status_code == 204


def test_internal_user_endpoint_requires_service_token(client):
    register(client)
    unauthorized = client.get("/internal/users/1")
    assert unauthorized.status_code == 403

    response = client.get(
        "/internal/users/1",
        headers={"X-Internal-Token": settings.internal_token},
    )
    assert response.status_code == 200
    assert response.json()["username"] == "maya"
    assert response.json()["email"] == "maya@example.com"


def test_moderator_role_is_reflected_in_new_tokens(client, db):
    register(client)
    user = db.scalar(select(AuthUser))
    user.role = "MODERATOR"
    db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    token = login.json()["access_token"]
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )
    assert claims["role"] == "MODERATOR"


def test_unknown_route_uses_consistent_error_envelope(client):
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["request_id"]
    assert response.headers["X-Request-ID"] == body["request_id"]


def _capture_mail(monkeypatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []

    def fake_send(settings, to, subject, text):
        sent.append({"to": to, "subject": subject, "text": text})

    monkeypatch.setattr(auth_router, "send_email", fake_send)
    return sent


def _token_from(text: str) -> str:
    match = re.search(r"https?://\S+[?&]token=([A-Za-z0-9_\-]+)", text)
    assert match, text
    return match.group(1)


def test_email_verification_flow(client, db, monkeypatch):
    monkeypatch.setattr(settings, "require_email_verification", True)
    sent = _capture_mail(monkeypatch)

    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "verification_required"
    assert body["access_token"] is None
    assert not client.cookies.get(settings.refresh_cookie_name)
    assert len(sent) == 1
    assert "Verify your Brief email" in sent[0]["subject"]

    user = db.scalar(select(AuthUser).where(AuthUser.username == "maya"))
    assert user.email_verified is False
    blocked = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"

    token = _token_from(sent[0]["text"])
    verified = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    assert verified.json()["access_token"]
    assert client.cookies.get(settings.refresh_cookie_name)

    db.expire_all()
    assert db.scalar(select(AuthUser).where(AuthUser.username == "maya")).email_verified is True

    replay = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "TOKEN_ALREADY_USED"

    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    assert login.status_code == 200
    assert db.scalar(select(EmailToken)).consumed_at is not None


def test_password_reset_flow(client, db, monkeypatch):
    sent = _capture_mail(monkeypatch)
    register(client)
    assert len(sent) == 0

    generic = client.post("/api/v1/auth/forgot-password", json={"email": "maya@example.com"})
    assert generic.status_code == 202
    assert len(sent) == 1
    token = _token_from(sent[0]["text"])

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "NewCorrectHorse99"},
    )
    assert reset.status_code == 200

    old = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    assert old.status_code == 401

    db.expire_all()
    assert all(token.revoked_at is not None for token in db.scalars(select(RefreshToken)).all())

    new = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "NewCorrectHorse99"},
    )
    assert new.status_code == 200


def test_login_lockout_after_repeated_failures(client, db):
    register(client)
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"identifier": "maya", "password": "WrongPassword42"},
        )
        assert response.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"identifier": "maya", "password": "CorrectHorse42"},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"

    db.expire_all()
    user = db.scalar(select(AuthUser))
    assert user.locked_until is not None


def test_log_email_transport_writes_link(caplog):
    caplog.set_level("INFO")
    send_email(settings, "maya@example.com", "Verify", "https://brief.test/verify?token=abc123")
    assert "https://brief.test/verify?token=abc123" in caplog.text
    assert "maya@example.com" in caplog.text

