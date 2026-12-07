"""FastAPI application factory with consistent cross-cutting behaviour."""
from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from .config import BaseServiceSettings
from .context import set_request_context
from .errors import error_body, install_exception_handlers
from .events import EventEnvelope, Handler, build_internal_events_router, pending_event_count
from .health import build_health_router
from .logging import configure_logging, get_logger
from .metrics import (
    DB_POOL_CHECKED_OUT,
    DB_POOL_OVERFLOW,
    DB_POOL_SIZE,
    HTTP_ERRORS,
    HTTP_LATENCY,
    HTTP_REQUESTS,
    OUTBOX_PENDING,
    observe_pool,
)

logger = get_logger("brief.request")


def _safe_identifier(value: str | None, fallback: str) -> str:
    if value and 0 < len(value) <= 64 and all(ch.isalnum() or ch in "-_." for ch in value):
        return value
    return fallback


def create_app(
    *,
    settings: BaseServiceSettings,
    title: str,
    description: str,
    routers: list[APIRouter],
    engine,
    session_factory: sessionmaker[Session],
    handlers: dict[str, Handler] | None = None,
    processed_model=None,
    outbox_model=None,
    readiness_checks: dict[str, Callable[[], bool]] | None = None,
    lifespan=None,
    version: str | None = None,
) -> FastAPI:
    configure_logging(settings.service_name, settings.log_level)
    version = version or settings.version

    app = FastAPI(
        title=f"Brief — {title}",
        description=description,
        version=version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.handlers = handlers or {}

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Requested-With", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    install_exception_handlers(app)

    def db_check() -> bool:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    checks = {"database": db_check}
    if readiness_checks:
        checks.update(readiness_checks)

    app.include_router(build_health_router(service_name=settings.service_name, version=version, readiness_checks=checks))

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        observe_pool(settings.service_name, engine)
        if outbox_model is not None:
            try:
                OUTBOX_PENDING.labels(service=settings.service_name).set(
                    pending_event_count(session_factory, outbox_model)
                )
            except Exception:
                logger.warning("outbox_metric_failed", exc_info=True)
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    if handlers is not None and processed_model is not None:
        app.include_router(
            build_internal_events_router(
                settings=settings,
                session_factory=session_factory,
                processed_model=processed_model,
                handlers=handlers,
                consumer_name=settings.service_name,
            )
        )

    for router in routers:
        app.include_router(router)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, Any]:
        return {
            "service": settings.service_name,
            "version": version,
            "environment": settings.environment,
            "docs": "/docs",
        }

    @app.middleware("http")
    async def request_observability(request: Request, call_next):
        fallback_id = str(uuid.uuid4())
        request_id = _safe_identifier(request.headers.get("x-request-id"), fallback_id)
        correlation_id = _safe_identifier(request.headers.get("x-correlation-id"), request_id)
        set_request_context(request_id, correlation_id)
        started = time.perf_counter()
        status_code = 500
        response: Response | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            logger.error(
                "request_failed",
                exc_info=True,
                extra={"method": request.method, "path": request.url.path},
            )
            response = JSONResponse(
                status_code=500,
                content=error_body("INTERNAL_ERROR", "An unexpected error occurred."),
            )
            status_code = 500
        finally:
            duration = time.perf_counter() - started
            route = request.scope.get("route")
            route_path = getattr(route, "path", None) or "unmatched"
            HTTP_REQUESTS.labels(
                service=settings.service_name,
                method=request.method,
                route=route_path,
                status=str(status_code),
            ).inc()
            HTTP_LATENCY.labels(
                service=settings.service_name,
                method=request.method,
                route=route_path,
            ).observe(duration)
            if status_code >= 500:
                HTTP_ERRORS.labels(
                    service=settings.service_name,
                    method=request.method,
                    route=route_path,
                ).inc()
            log = logger.debug if route_path in {"/health", "/ready", "/metrics"} else logger.info
            log(
                "request_completed",
                extra={
                    "method": request.method,
                    "path": route_path,
                    "status": status_code,
                    "duration_ms": round(duration * 1000, 2),
                },
            )
        assert response is not None
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    return app
