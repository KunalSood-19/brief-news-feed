from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from brief_common.models import (
    OutboxEventMixin,
    ProcessedEventMixin,
    bigint_type,
    datetime6_type,
    utcnow,
)


class Base(DeclarativeBase):
    pass


class Report(Base):
    __tablename__ = "REPORTS"
    __table_args__ = (
        Index("ix_reports_status_created", "status", "created_at", "report_id"),
        Index("ix_reports_post_status", "post_id", "status"),
        Index("ix_reports_reporter_created", "reporter_id", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    report_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True, autoincrement=True)
    reporter_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    post_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    resolution: Mapped[str | None] = mapped_column(String(16), nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(bigint_type(), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(datetime6_type(), nullable=True)
    post_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        datetime6_type(), nullable=False, default=utcnow, onupdate=utcnow
    )


class ModerationAction(Base):
    __tablename__ = "MODERATION_ACTIONS"
    __table_args__ = (
        Index("ix_actions_created", "created_at", "action_id"),
        Index("ix_actions_post", "post_id", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    action_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True, autoincrement=True)
    report_id: Mapped[int | None] = mapped_column(bigint_type(), nullable=True)
    post_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    actor_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class OutboxEvent(OutboxEventMixin, Base):
    __tablename__ = "OUTBOX_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "PROCESSED_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}
