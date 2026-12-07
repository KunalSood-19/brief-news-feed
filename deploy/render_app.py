"""Single-process ASGI dispatcher for Render (fits comfortably in 512MB RAM)."""
from __future__ import annotations

import os
import re
import sys
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

SERVICES_DIR = os.environ.get("SERVICES_DIR", "/srv/services")
PORT = os.environ.get("PORT", "10000")
DATA_DIR = os.environ.get("DATA_DIR", "/tmp/brief-data")

SERVICE_SPECS = [
    ("auth-service", "auth.db", f"http://127.0.0.1:{PORT}/_internal_events/user-service"),
    ("user-service", "user.db", ""),
    ("social-graph-service", "social_graph.db", f"http://127.0.0.1:{PORT}/_internal_events/feed-service"),
    (
        "post-service",
        "post.db",
        (
            f"http://127.0.0.1:{PORT}/_internal_events/feed-service,"
            f"http://127.0.0.1:{PORT}/_internal_events/interaction-service,"
            f"http://127.0.0.1:{PORT}/_internal_events/moderation-service"
        ),
    ),
    ("feed-service", "feed.db", ""),
    ("interaction-service", "interaction.db", ""),
    ("media-service", "media.db", ""),
    ("moderation-service", "moderation.db", ""),
]


def _load_service_app(service_name: str, db_name: str, subscribers: str) -> FastAPI:
    os.environ["DATABASE_URL"] = f"sqlite:///{DATA_DIR}/{db_name}"
    os.environ["EVENT_SUBSCRIBERS"] = subscribers

    # Clear previously loaded `app` package modules so each service loads cleanly.
    for mod_name in list(sys.modules.keys()):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]

    svc_path = os.path.join(SERVICES_DIR, service_name)
    if sys.path and sys.path[0].startswith(SERVICES_DIR):
        sys.path[0] = svc_path
    else:
        sys.path.insert(0, svc_path)

    import app.main as svc_main  # type: ignore

    return svc_main.app


APPS: dict[str, FastAPI] = {
    name: _load_service_app(name, db, subs) for name, db, subs in SERVICE_SPECS
}

_RE_POST_INTERACTIONS = re.compile(r"^/api/v1/posts/[0-9]+/(like|comments|interactions)$")
_RE_COMMENTS = re.compile(r"^/api/v1/comments(/|$)")
_RE_USER_POSTS = re.compile(r"^/api/v1/users/[0-9]+/posts$")
_RE_FOLLOWS_BLOCKS = re.compile(r"^/api/v1/(follows|blocks)(/|$)")
_RE_REPORTS_MOD = re.compile(r"^/api/v1/(reports|moderation)(/|$)")
_RE_SOCIAL_USER_COUNTS = re.compile(r"^/internal/users/[^/]+/counts$")


def _resolve_target(path: str) -> tuple[FastAPI | None, str]:
    if path.startswith("/_internal_events/"):
        svc_name = path.split("/", 3)[2]
        return APPS.get(svc_name), "/internal/events"

    if path.startswith("/internal/"):
        if _RE_SOCIAL_USER_COUNTS.match(path) or path.startswith(
            ("/internal/follows/", "/internal/blocks/", "/internal/relationships/")
        ):
            return APPS["social-graph-service"], path
        if path.startswith("/internal/users/"):
            return APPS["auth-service"], path
        if path.startswith("/internal/profiles"):
            return APPS["user-service"], path
        if path.startswith("/internal/posts"):
            return APPS["post-service"], path
        if path.startswith("/internal/interactions"):
            return APPS["interaction-service"], path
        if path.startswith("/internal/media"):
            return APPS["media-service"], path
        return None, path

    if path.startswith("/api/v1/auth/"):
        return APPS["auth-service"], path
    if _RE_POST_INTERACTIONS.match(path) or _RE_COMMENTS.match(path):
        return APPS["interaction-service"], path
    if _RE_USER_POSTS.match(path) or path.startswith("/api/v1/posts"):
        return APPS["post-service"], path
    if path.startswith("/api/v1/feed"):
        return APPS["feed-service"], path
    if path.startswith("/api/v1/users"):
        return APPS["user-service"], path
    if _RE_FOLLOWS_BLOCKS.match(path):
        return APPS["social-graph-service"], path
    if path.startswith("/api/v1/media"):
        return APPS["media-service"], path
    if _RE_REPORTS_MOD.match(path):
        return APPS["moderation-service"], path
    return None, path


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    async with AsyncExitStack() as stack:
        for child in APPS.values():
            await stack.enter_async_context(child.router.lifespan_context(child))
        yield


class GatewayDispatcher:
    def __init__(self) -> None:
        self._lifespan_app = FastAPI(lifespan=_lifespan)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan_app(scope, receive, send)
            return

        if scope["type"] != "http":
            resp = JSONResponse({"error": {"code": "NOT_FOUND", "message": "Not found."}}, status_code=404)
            await resp(scope, receive, send)
            return

        path: str = scope.get("path", "/")
        if path == "/health":
            resp = JSONResponse({"status": "ok", "service": "brief-gateway"})
            await resp(scope, receive, send)
            return

        # Block public internet access to /internal/* and /_internal_events/*.
        if path.startswith("/internal/") or path.startswith("/_internal_events/"):
            headers = dict(scope.get("headers") or [])
            client = scope.get("client")
            is_loopback = bool(client and client[0] in ("127.0.0.1", "::1"))
            has_forwarded = b"x-forwarded-for" in headers
            if not is_loopback or has_forwarded:
                resp = JSONResponse(
                    {"error": {"code": "NOT_FOUND", "message": "Not found."}},
                    status_code=404,
                )
                await resp(scope, receive, send)
                return

        target, rewritten_path = _resolve_target(path)
        if target is None:
            resp = JSONResponse(
                {"error": {"code": "NOT_FOUND", "message": "Not found."}},
                status_code=404,
            )
            await resp(scope, receive, send)
            return

        if rewritten_path != path:
            scope = dict(scope)
            scope["path"] = rewritten_path
            scope["raw_path"] = rewritten_path.encode("utf-8")

        await target(scope, receive, send)


_cors_origins = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",")
    if origin.strip()
]

app = CORSMiddleware(
    GatewayDispatcher(),
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Requested-With", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
    max_age=600,
)
