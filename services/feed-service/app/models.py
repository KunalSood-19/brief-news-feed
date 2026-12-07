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


class FollowingProjection(Base):
    """Read-model of the social graph, fed by follow/unfollow events.

    The feed service never joins another service's database. This table is a
    local projection that can always be rebuilt from ``USER_FOLLOWED`` and
    ``USER_UNFOLLOWED`` events, or refreshed from the social graph.
    """

    __tablename__ = "FOLLOWING_PROJECTION"
    __table_args__ = (
        Index("ix_following_projection_followed", "followed_id", "user_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    user_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    followed_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class ProjectionState(Base):
    __tablename__ = "PROJECTION_STATE"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    user_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    synced_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class OutboxEvent(OutboxEventMixin, Base):
    __tablename__ = "OUTBOX_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "PROCESSED_EVENTS"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}
