"""Optional demo data for a locally running Brief stack.

This is development convenience only: the application never seeds itself.
Run it after `scripts/run-local.ps1` when you want a populated feed to click
through:

    .\\.venv\\Scripts\\python.exe scripts/seed_demo.py

It creates four demo accounts (one moderator), a handful of posts, follows,
likes and comments. The accounts use a publicly documented development
password. Never run this against a deployment you care about.

Demo accounts (password: `brief-demo-password-1`):

    ada        Ada Lovelace      regular reader, posts about computing
    grace      Grace Hopper      regular reader, posts about compilers
    octavia    Octavia Butler    regular reader, posts about writing
    moderator  Brief Moderator   MODERATOR role, sees the report queue
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time

import httpx

PASSWORD = "brief-demo-password-1"
BASE = {
    "auth": "http://127.0.0.1:8001",
    "user": "http://127.0.0.1:8002",
    "social": "http://127.0.0.1:8003",
    "post": "http://127.0.0.1:8004",
    "feed": "http://127.0.0.1:8005",
    "interaction": "http://127.0.0.1:8006",
    "media": "http://127.0.0.1:8007",
    "moderation": "http://127.0.0.1:8008",
}

DEMO_USERS = [
    ("ada", "Ada Lovelace", "USER"),
    ("grace", "Grace Hopper", "USER"),
    ("octavia", "Octavia Butler", "USER"),
    ("moderator", "Brief Moderator", "MODERATOR"),
]

POSTS = [
    ("ada", "Notes on the Analytical Engine: a machine can weave algebraic patterns the way a loom weaves flowers."),
    ("grace", "The most dangerous phrase in the language is, ‘we've always done it this way.’"),
    ("octavia", "Begin with a character who wants something. Everything else is weather."),
    ("ada", "A short reading list for anyone new to computing history — start with the primary sources."),
    ("grace", "Debugging is twice as hard as writing the code. Write it as simply as you can."),
]


def call(
    client: httpx.Client,
    service: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    expected: tuple[int, ...] = (200, 201, 204),
    **kwargs,
) -> httpx.Response:
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.request(method, f"{BASE[service]}{path}", headers=headers, **kwargs)
    if response.status_code not in expected:
        raise SystemExit(
            f"{service} {method} {path} -> {response.status_code}: {response.text}"
        )
    return response


def database_path() -> str:
    configured = os.environ.get("AUTH_DATABASE_URL", "")
    if configured.startswith("sqlite:///"):
        return configured.replace("sqlite:///", "", 1)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, ".local", "data", "auth.db")


def ensure_account(client: httpx.Client, username: str, display_name: str) -> tuple[str, int]:
    response = call(
        client,
        "auth",
        "POST",
        "/api/v1/auth/register",
        json={
            "email": f"{username}@brief.example",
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


def main() -> int:
    if not os.path.exists(database_path()):
        raise SystemExit(
            "The local auth database was not found. Start the stack with "
            "scripts/run-local.ps1 first."
        )

    with httpx.Client(timeout=20.0) as client:
        tokens: dict[str, str] = {}
        ids: dict[str, int] = {}
        for username, display_name, _ in DEMO_USERS:
            token, user_id = ensure_account(client, username, display_name)
            tokens[username] = token
            ids[username] = user_id
            print(f"account  {username:<10} user_id={user_id}")

        with sqlite3.connect(database_path()) as connection:
            connection.execute(
                "UPDATE AUTH_USERS SET role = 'MODERATOR' WHERE username = 'moderator'"
            )
            connection.commit()
        response = call(
            client,
            "auth",
            "POST",
            "/api/v1/auth/login",
            json={"identifier": "moderator", "password": PASSWORD},
        )
        tokens["moderator"] = response.json()["access_token"]
        print("account  moderator  promoted to MODERATOR")

        # The profile projection is asynchronous in a RabbitMQ deployment; poll
        # briefly so the seed works right after a fresh start.
        for username, _, _ in DEMO_USERS:
            for _attempt in range(20):
                found = call(
                    client,
                    "user",
                    "GET",
                    f"/api/v1/users/{ids[username]}",
                    token=tokens["ada"],
                    expected=(200, 404),
                )
                if found.status_code == 200:
                    break
                time.sleep(0.25)

        follows = [("ada", "grace"), ("ada", "octavia"), ("grace", "ada"), ("octavia", "ada")]
        for follower, followed in follows:
            call(
                client,
                "social",
                "PUT",
                f"/api/v1/follows/{ids[followed]}",
                token=tokens[follower],
            )
        print(f"follows  {len(follows)} relationships")

        post_ids: dict[str, list[int]] = {username: [] for username, _, _ in DEMO_USERS}
        for index, (username, body) in enumerate(POSTS):
            created = call(
                client,
                "post",
                "POST",
                "/api/v1/posts",
                token=tokens[username],
                headers={"Idempotency-Key": f"demo-{username}-{index}-v1"},
                json={"body": body},
            ).json()
            post_ids[username].append(created["post_id"])

        # A second author's post can already be liked/commented on by the first.
        liked = 0
        for username, ids_for_user in post_ids.items():
            for post_id in ids_for_user:
                for admirer in ("ada", "grace", "octavia"):
                    if admirer == username:
                        continue
                    call(
                        client,
                        "interaction",
                        "PUT",
                        f"/api/v1/posts/{post_id}/like",
                        token=tokens[admirer],
                    )
                    liked += 1
        print(f"likes    {liked} reactions")

        commenter = "octavia"
        for username, ids_for_user in post_ids.items():
            if username == commenter:
                continue
            for post_id in ids_for_user[:1]:
                call(
                    client,
                    "interaction",
                    "POST",
                    f"/api/v1/posts/{post_id}/comments",
                    token=tokens[commenter],
                    json={"body": "This is worth sitting with. Thank you for writing it."},
                )
        print("comments added")

    print("\nDemo data ready. Sign in with any account above.")
    print(f"Password for all demo accounts: {PASSWORD}")
    print("Moderator account sees the moderation queue at /moderation.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except httpx.HTTPError as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
