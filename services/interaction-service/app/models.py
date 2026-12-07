from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, String, Text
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


class Like(Base):
    __tablename__ = "LIKES"
    __table_args__ = (
        Index("ix_likes_post", "post_id", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    post_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    user_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(datetime6_type(), nullable=False, default=utcnow)


class Comment(Base):
    __tablename__ = "COMMENTS"
    __table_args__ = (
        Index("ix_comments_post_created", "post_id", "created_at", "comment_id"),
        Index("ix_comments_author", "author_id", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    comment_id: Mapped[int] = mapped_column(bigint_type(), primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    author_id: Mapped[int] = mapped_column(bigint_type(), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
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
