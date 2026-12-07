"""Request-scoped context values used by structured logging."""
from __future__ import annotations

from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")
correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")


def set_request_context(request_id: str, correlation_id: str | None = None) -> None:
    request_id_ctx.set(request_id)
    correlation_id_ctx.set(correlation_id or request_id)


def get_request_id() -> str:
    return request_id_ctx.get()


def get_correlation_id() -> str:
    return correlation_id_ctx.get()
