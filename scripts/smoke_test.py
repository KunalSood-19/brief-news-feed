"""End-to-end smoke test for a locally running Brief stack.

Run after `scripts/run-local.ps1`:

    .\.venv\Scripts\python.exe scripts\smoke_test.py

It exercises registration, profiles, follows, posts, feed hydration, likes,
comments, media, blocks, reports, moderation and refresh-token rotation against
the eight services using their local ports. It prints each verified behaviour and
exits non-zero on the first failure.
"""

from __future__ import annotations

import io
import os
import sqlite3
import sys
import time
import uuid
from typing import Any

import httpx
from PIL import Image

PORTS = {
    "auth": 8001,
    "user": 8002,
    "social": 8003,
    "post": 8004,
    "feed": 8005,
    "interaction": 8006,
    "media": 8007,
    "moderation": 8008,
}
BASE = {name: f"http://127.0.0.1:{port}" for name, port in PORTS.items()}
PASSWORD = "brief-smoke-password-1"


def call(
    client: httpx.Client,
    service: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    expected: int | tuple[int, ...] = 200,
    **kwargs: Any,
) -> httpx.Response:
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.request(method, f"{BASE[service]}{path}", headers=headers, **kwargs)
    allowed = (expected,) if isinstance(expected, int) else expected
    if response.status_code not in allowed:
        raise AssertionError(
            f"{method} {path} on {service} returned {response.status_code}: {response.text}"
        )
    return response


def ok(message: str) -> None:
    print(f"  ok  {message}")


def register(client: httpx.Client, username: str, display_name: str) -> tuple[str, int]:
    response = call(
        client,
        "auth",
        "POST",
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "display_name": display_name,
            "password": PASSWORD,
        },
        expected=(201, 409),
    )
    if response.status_code == 409:
        response = call(
            client,
            "auth",
            "POST",
            "/api/v1/auth/login",
            json={"identifier": username, "password": PASSWORD},
        )
    body = response.json()
    return body["access_token"], body["user"]["user_id"]


def promote_moderator(username: str) -> None:
    database = os.environ.get(
        "AUTH_DATABASE_URL",
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            ".local",
            "data",
            "auth.db",
        ),
    )
    if database.startswith("sqlite:///"):
        database = database.replace("sqlite:///", "", 1)
    elif "://" in database:
        raise SystemExit("Set AUTH_DATABASE_URL to a sqlite path for the smoke test.")
    path = database
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE AUTH_USERS SET role = 'MODERATOR' WHERE username = ?", (username,)
        )
        connection.commit()


def wait_until(check, description: str, timeout: float = 20.0, interval: float = 0.5):
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            result = check()
            if result:
                return result
        except Exception as exc:  # noqa: BLE001 - polling intentionally tolerant
            last_error = exc
        time.sleep(interval)
    raise AssertionError(f"Timed out waiting for {description}: {last_error}")


def main() -> int:
    suffix = uuid.uuid4().hex[:8]
    alice_name = f"alice_{suffix}"
    bob_name = f"bob_{suffix}"
    mod_name = f"mod_{suffix}"

    print("Brief end-to-end smoke test")
    with httpx.Client(timeout=20.0, follow_redirects=False) as client:
        for service, base in BASE.items():
            health = call(client, service, "GET", "/health")
            assert health.json()["status"] == "ok"
        ok("all eight services are healthy")

        alice_token, alice_id = register(client, alice_name, "Alice Smoke")
        bob_token, bob_id = register(client, bob_name, "Bob Smoke")
        mod_token, mod_id = register(client, mod_name, "Moderator Smoke")
        promote_moderator(mod_name)
        mod_login = call(
            client,
            "auth",
            "POST",
            "/api/v1/auth/login",
            json={"identifier": mod_name, "password": PASSWORD},
        )
        mod_token = mod_login.json()["access_token"]
        assert mod_login.json()["user"]["role"] == "MODERATOR"
        ok("registered three accounts and promoted a moderator")

        profile = wait_until(
            lambda: call(
                client, "user", "GET", f"/api/v1/users/{alice_id}", token=alice_token
            ).json(),
            "alice profile projection",
        )
        assert profile["username"] == alice_name
        updated = call(
            client,
            "user",
            "PATCH",
            "/api/v1/users/me",
            token=alice_token,
            json={"display_name": "Alice Updated", "bio": "Reading the news slowly."},
        ).json()
        assert updated["display_name"] == "Alice Updated"
        ok("profiles are projected and editable")

        search = call(
            client,
            "user",
            "GET",
            "/api/v1/users/search",
            token=alice_token,
            params={"q": bob_name},
        ).json()
        assert any(item["user_id"] == bob_id for item in search["items"])
        ok("user search returns the new account")

        alice_post = call(
            client,
            "post",
            "POST",
            "/api/v1/posts",
            token=alice_token,
            headers={"Idempotency-Key": f"alice-{suffix}-1"},
            json={"body": "Alice: a first considered post."},
            expected=201,
        ).json()
        replay = call(
            client,
            "post",
            "POST",
            "/api/v1/posts",
            token=alice_token,
            headers={"Idempotency-Key": f"alice-{suffix}-1"},
            json={"body": "Alice: a first considered post."},
            expected=200,
        )
        assert replay.headers.get("X-Idempotent-Replay") == "true"
        assert replay.json()["post_id"] == alice_post["post_id"]
        ok("post publishing is idempotent")

        bob_post = call(
            client,
            "post",
            "POST",
            "/api/v1/posts",
            token=bob_token,
            headers={"Idempotency-Key": f"bob-{suffix}-1"},
            json={"body": "Bob: something worth following."},
            expected=201,
        ).json()

        follow = call(
            client, "social", "PUT", f"/api/v1/follows/{bob_id}", token=alice_token
        ).json()
        assert follow["following"] is True

        def feed_contains_bob():
            data = call(
                client,
                "feed",
                "GET",
                "/api/v1/feed/home",
                token=alice_token,
                params={"limit": 20},
            ).json()
            return data if any(item["post_id"] == bob_post["post_id"] for item in data["items"]) else None

        feed = wait_until(feed_contains_bob, "bob's post to appear in alice's feed")
        assert feed["items"][0]["author"]["username"] == bob_name
        ok("following a user puts their post in the home feed")

        like = call(
            client,
            "interaction",
            "PUT",
            f"/api/v1/posts/{bob_post['post_id']}/like",
            token=alice_token,
        ).json()
        assert like["liked"] is True and like["changed"] is True
        like_again = call(
            client,
            "interaction",
            "PUT",
            f"/api/v1/posts/{bob_post['post_id']}/like",
            token=alice_token,
        ).json()
        assert like_again["changed"] is False and like_again["likes_count"] == 1
        ok("likes are idempotent")

        comment = call(
            client,
            "interaction",
            "POST",
            f"/api/v1/posts/{bob_post['post_id']}/comments",
            token=alice_token,
            json={"body": "A useful comment."},
            expected=201,
        ).json()
        comments = call(
            client,
            "interaction",
            "GET",
            f"/api/v1/posts/{bob_post['post_id']}/comments",
            token=bob_token,
        ).json()
        assert comments["items"][0]["comment_id"] == comment["comment_id"]
        call(
            client,
            "interaction",
            "DELETE",
            f"/api/v1/comments/{comment['comment_id']}",
            token=alice_token,
            expected=204,
        )
        ok("comments can be created, listed and deleted by their author")

        hydrated = call(
            client,
            "feed",
            "GET",
            "/api/v1/feed/home",
            token=alice_token,
            params={"limit": 20},
        ).json()
        bob_item = next(item for item in hydrated["items"] if item["post_id"] == bob_post["post_id"])
        assert bob_item["interactions"]["likes_count"] == 1
        ok("feed hydration includes interaction summaries")

        png = io.BytesIO()
        Image.new("RGB", (320, 240), (35, 90, 130)).save(png, format="PNG")
        media = call(
            client,
            "media",
            "POST",
            "/api/v1/media",
            token=alice_token,
            files={"file": ("smoke.png", png.getvalue(), "image/png")},
            data={"purpose": "POST"},
            expected=201,
        ).json()
        media_post = call(
            client,
            "post",
            "POST",
            "/api/v1/posts",
            token=alice_token,
            headers={"Idempotency-Key": f"alice-media-{suffix}"},
            json={"body": "A post with an image.", "media_id": media["media_id"]},
            expected=201,
        ).json()
        assert media_post["media_url"]
        served = call(
            client, "media", "GET", f"/api/v1/media/{media['media_id']}", token=bob_token
        )
        assert served.headers["content-type"] == "image/webp"
        ok("media uploads are transcoded to WebP and served through visibility checks")

        block = call(
            client, "social", "PUT", f"/api/v1/blocks/{bob_id}", token=alice_token
        ).json()
        assert block["blocked"] is True
        hidden_feed = call(
            client,
            "feed",
            "GET",
            "/api/v1/feed/home",
            token=alice_token,
            params={"limit": 20},
        ).json()
        assert all(item["post_id"] != bob_post["post_id"] for item in hidden_feed["items"])
        call(
            client, "social", "DELETE", f"/api/v1/blocks/{bob_id}", token=alice_token
        )
        ok("blocking removes a user's posts from the feed")

        report = call(
            client,
            "moderation",
            "POST",
            "/api/v1/reports",
            token=alice_token,
            json={"post_id": bob_post["post_id"], "reason": "SPAM", "details": "Smoke test report"},
            expected=201,
        ).json()
        queue = call(
            client, "moderation", "GET", "/api/v1/moderation/reports", token=mod_token
        ).json()
        assert any(item["report_id"] == report["report_id"] for item in queue["items"])
        resolved = call(
            client,
            "moderation",
            "POST",
            f"/api/v1/moderation/reports/{report['report_id']}/resolve",
            token=mod_token,
            json={"action": "HIDE", "reason": "Confirmed by smoke test"},
        ).json()
        assert resolved["status"] == "RESOLVED"
        hidden = call(
            client,
            "post",
            "GET",
            f"/api/v1/posts/{bob_post['post_id']}",
            token=alice_token,
            expected=404,
        )
        assert hidden.json()["error"]["code"] == "POST_NOT_FOUND"
        call(
            client,
            "moderation",
            "POST",
            f"/api/v1/moderation/posts/{bob_post['post_id']}/restore",
            token=mod_token,
            json={"reason": "Smoke test restore"},
        )
        call(
            client,
            "post",
            "GET",
            f"/api/v1/posts/{bob_post['post_id']}",
            token=alice_token,
        )
        ok("moderators can hide and restore posts through the report queue")

        sessions = call(client, "auth", "GET", "/api/v1/auth/sessions", token=alice_token).json()
        assert sessions and all("token_id" in item for item in sessions)
        ok("session listing works")

        with httpx.Client(timeout=20.0) as cookie_client:
            login = cookie_client.post(
                f"{BASE['auth']}/api/v1/auth/login",
                json={"identifier": alice_name, "password": PASSWORD},
            )
            assert login.status_code == 200
            assert "brief_refresh" in cookie_client.cookies
            session_list = cookie_client.get(
                f"{BASE['auth']}/api/v1/auth/sessions",
                headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            )
            assert session_list.status_code == 200
            assert session_list.json()[0]["current"] is True
            denied = cookie_client.post(f"{BASE['auth']}/api/v1/auth/refresh")
            assert denied.status_code == 403
            refreshed = cookie_client.post(
                f"{BASE['auth']}/api/v1/auth/refresh",
                headers={"X-Requested-With": "brief"},
            )
            assert refreshed.status_code == 200
            assert refreshed.json()["access_token"] != login.json()["access_token"]
            logout = cookie_client.post(
                f"{BASE['auth']}/api/v1/auth/logout",
                headers={"X-Requested-With": "brief"},
            )
            assert logout.status_code == 204
        ok("refresh-token rotation, CSRF header and logout work")

        disposable = call(
            client,
            "post",
            "POST",
            "/api/v1/posts",
            token=alice_token,
            headers={"Idempotency-Key": f"alice-delete-{suffix}"},
            json={"body": "This post will be deleted."},
            expected=201,
        ).json()
        call(
            client,
            "post",
            "DELETE",
            f"/api/v1/posts/{disposable['post_id']}",
            token=alice_token,
            expected=204,
        )
        call(
            client,
            "post",
            "GET",
            f"/api/v1/posts/{disposable['post_id']}",
            token=alice_token,
            expected=404,
        )
        ok("post deletion removes the post")

    print("\nAll smoke checks passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
