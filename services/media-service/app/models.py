from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, String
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


class Media(Base):
    __tablename__ = "MEDIA"
    __table_args__ = (
        Index("ix_media_owner_created", "owner_id", "created_at"),
        Index("ix_media_post", "post_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    media_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="READY")
    content_type: Mapped[str] = mapped_column(String(64), nullable=False, default="image/webp")
    width: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    height: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    size_bytes: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    post_id: Mapped[int | None] = mapped_column(bigint_type(), nullable=True)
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
