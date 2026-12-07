from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index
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


class Follow(Base):
    __tablename__ = "FOLLOWS"
    __table_args__ = (
        Index("ix_follows_followed_follower", "followed_id", "follower_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    follower_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    followed_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class Block(Base):
    __tablename__ = "BLOCKS"
    __table_args__ = (
        Index("ix_blocks_blocked_blocker", "blocked_id", "blocker_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    blocker_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    blocked_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class OutboxEvent(OutboxEventMixin, Base):
    __tablename__ = "OUTBOX_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "PROCESSED_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}
