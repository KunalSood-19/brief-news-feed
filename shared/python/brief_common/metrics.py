"""Prometheus metrics shared by services."""
from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "brief_http_requests_total",
    "HTTP requests handled by a Brief service.",
    ["service", "method", "route", "status"],
)
HTTP_LATENCY = Histogram(
    "brief_http_request_duration_seconds",
    "HTTP request latency.",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 2.5, 5.0, 10.0),
)
HTTP_ERRORS = Counter(
    "brief_http_errors_total",
    "HTTP responses with status >= 500.",
    ["service", "method", "route"],
)
DB_POOL_SIZE = Gauge(
    "brief_db_pool_size",
    "Configured database pool size.",
    ["service"],
)
DB_POOL_CHECKED_OUT = Gauge(
    "brief_db_pool_checked_out",
    "Database connections currently checked out.",
    ["service"],
)
DB_POOL_OVERFLOW = Gauge(
    "brief_db_pool_overflow",
    "Database pool overflow connections.",
    ["service"],
)
OUTBOX_PENDING = Gauge(
    "brief_outbox_pending_events",
    "Domain events awaiting publication.",
    ["service"],
)
EVENTS_PUBLISHED = Counter(
    "brief_events_published_total",
    "Outbox events published.",
    ["service", "event_type"],
)
EVENTS_CONSUMED = Counter(
    "brief_events_consumed_total",
    "Events consumed.",
    ["service", "event_type", "result"],
)
EVENT_FAILURES = Counter(
    "brief_event_failures_total",
    "Event handler or publication failures.",
    ["service", "event_type"],
)
CACHE_EVENTS = Counter(
    "brief_cache_events_total",
    "Cache operations.",
    ["service", "result"],
)
FEED_LATENCY = Histogram(
    "brief_feed_generation_seconds",
    "Feed generation latency.",
    ["service", "cache"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 2.0, 5.0),
)
MODERATION_BACKLOG = Gauge(
    "brief_moderation_pending_reports",
    "Reports awaiting moderation.",
    ["service"],
)


def observe_pool(service: str, engine) -> None:
    pool = getattr(engine, "pool", None)
    if pool is None:
        return
    try:
        DB_POOL_SIZE.labels(service=service).set(pool.size())
    except (AttributeError, NotImplementedError):
        DB_POOL_SIZE.labels(service=service).set(0)
    try:
        DB_POOL_CHECKED_OUT.labels(service=service).set(pool.checkedout())
    except (AttributeError, NotImplementedError):
        DB_POOL_CHECKED_OUT.labels(service=service).set(0)
    try:
        DB_POOL_OVERFLOW.labels(service=service).set(pool.overflow())
    except (AttributeError, NotImplementedError):
        DB_POOL_OVERFLOW.labels(service=service).set(0)
