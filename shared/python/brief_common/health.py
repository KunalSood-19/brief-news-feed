"""Liveness and readiness endpoints."""
from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .logging import get_logger

logger = get_logger("brief.health")


def build_health_router(
    *,
    service_name: str,
    version: str,
    readiness_checks: dict[str, Callable[[], bool]] | None = None,
) -> APIRouter:
    router = APIRouter(tags=["health"])
    checks = readiness_checks or {}

    @router.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": service_name, "version": version}

    @router.get("/ready")
    def ready() -> JSONResponse:
        results: dict[str, str] = {}
        healthy = True
        for name, check in checks.items():
            try:
                ok = bool(check())
            except Exception:
                logger.warning("readiness_check_failed", extra={"check": name}, exc_info=True)
                ok = False
            results[name] = "ok" if ok else "error"
            healthy = healthy and ok
        body = {
            "status": "ok" if healthy else "degraded",
            "service": service_name,
            "version": version,
            "checks": results,
        }
        return JSONResponse(status_code=200 if healthy else 503, content=body)

    return router
