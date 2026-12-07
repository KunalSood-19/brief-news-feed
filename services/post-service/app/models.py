from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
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


class Post(Base):
    __tablename__ = "POSTS"
    __table_args__ = (
        UniqueConstraint("author_id", "request_key", name="uq_posts_author_request"),
        Index("ix_posts_author_created", "author_id", "created_at", "post_id"),
        Index("ix_posts_status_created", "status", "created_at", "post_id"),
        CheckConstraint("status IN ('ACTIVE','HIDDEN','DELETED')", name="ck_posts_status"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    post_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True, autoincrement=True)
    author_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    request_key: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        datetime6_type(), nullable=False, default=utcnow, onupdate=utcnow
    )


class OutboxEvent(OutboxEventMixin, Base):
    __tablename__ = "OUTBOX_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "PROCESSED_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}
