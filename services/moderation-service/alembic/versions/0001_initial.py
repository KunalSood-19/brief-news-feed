"""Initial moderation schema.

Revision ID: 0001_moderation
Revises:
Create Date: 2026-12-07
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0001_moderation"
down_revision = None
branch_labels = None
depends_on = None

BigInt = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
DT6 = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")

def _now_default() -> sa.TextClause:
    """CURRENT_TIMESTAMP with matching precision (MySQL DATETIME(6))."""
    if op.get_context().dialect.name == "mysql":
        return sa.text("CURRENT_TIMESTAMP(6)")
    return sa.text("CURRENT_TIMESTAMP")



def upgrade() -> None:
    op.create_table(
        "REPORTS",
        sa.Column("report_id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("reporter_id", BigInt, nullable=False),
        sa.Column("post_id", BigInt, nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("resolution", sa.String(16), nullable=True),
        sa.Column("resolved_by", BigInt, nullable=True),
        sa.Column("resolved_at", DT6, nullable=True),
        sa.Column("post_snapshot", sa.JSON(), nullable=True),
        sa.Column("created_at", DT6, nullable=False, server_default=_now_default()),
        sa.Column("updated_at", DT6, nullable=False, server_default=_now_default()),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index(
        "ix_reports_status_created", "REPORTS", ["status", "created_at", "report_id"]
    )
    op.create_index("ix_reports_post_status", "REPORTS", ["post_id", "status"])
    op.create_index(
        "ix_reports_reporter_created", "REPORTS", ["reporter_id", "created_at"]
    )

    op.create_table(
        "MODERATION_ACTIONS",
        sa.Column("action_id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("report_id", BigInt, nullable=True),
        sa.Column("post_id", BigInt, nullable=False),
        sa.Column("actor_id", BigInt, nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", DT6, nullable=False, server_default=_now_default()),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_actions_created", "MODERATION_ACTIONS", ["created_at", "action_id"])
    op.create_index("ix_actions_post", "MODERATION_ACTIONS", ["post_id", "created_at"])

    op.create_table(
        "OUTBOX_EVENTS",
        sa.Column("id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("event_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("occurred_at", DT6, nullable=False, server_default=_now_default()),
        sa.Column("source_service", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column("published_at", DT6, nullable=True),
        sa.Column("next_attempt_at", DT6, nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_OUTBOX_EVENTS_event_id", "OUTBOX_EVENTS", ["event_id"], unique=True)
    op.create_index("ix_OUTBOX_EVENTS_event_type", "OUTBOX_EVENTS", ["event_type"])

    op.create_table(
        "PROCESSED_EVENTS",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("consumer", sa.String(64), primary_key=True),
        sa.Column("processed_at", DT6, nullable=False, server_default=_now_default()),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    op.drop_table("PROCESSED_EVENTS")
    op.drop_index("ix_OUTBOX_EVENTS_event_type", table_name="OUTBOX_EVENTS")
    op.drop_index("ix_OUTBOX_EVENTS_event_id", table_name="OUTBOX_EVENTS")
    op.drop_table("OUTBOX_EVENTS")
    op.drop_index("ix_actions_post", table_name="MODERATION_ACTIONS")
    op.drop_index("ix_actions_created", table_name="MODERATION_ACTIONS")
    op.drop_table("MODERATION_ACTIONS")
    op.drop_index("ix_reports_reporter_created", table_name="REPORTS")
    op.drop_index("ix_reports_post_status", table_name="REPORTS")
    op.drop_index("ix_reports_status_created", table_name="REPORTS")
    op.drop_table("REPORTS")
