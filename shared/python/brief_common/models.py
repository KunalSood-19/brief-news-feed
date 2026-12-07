"""Portable column types and infrastructure mixins.

Services define their own ``Base`` and import these mixins so that every
service still owns its metadata and migrations.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Integer, JSON, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> datetime:
    """Naive UTC timestamp used consistently across services."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def bigint_type():
    # SQLite only auto-increments INTEGER PRIMARY KEY values.
    return BigInteger().with_variant(Integer, "sqlite")


def datetime6_type():
    return DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        datetime6_type(), nullable=False, default=utcnow, onupdate=utcnow
    )


class OutboxEventMixin:
    """Transactional outbox row. Declared in every service's own database."""

    id: Mapped[int] = mapped_column(bigint_type(), primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    occurred_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)
    source_service: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(datetime6_type(), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(datetime6_type(), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProcessedEventMixin:
    """Idempotency ledger for at-least-once event delivery."""

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    consumer: Mapped[str] = mapped_column(String(64), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class OutboxEvent(OutboxEventMixin):
    __tablename__ = "OUTBOX_EVENTS"


class ProcessedEvent(ProcessedEventMixin):
    __tablename__ = "PROCESSED_EVENTS"
