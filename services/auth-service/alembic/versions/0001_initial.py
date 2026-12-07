"""Initial auth schema.

Revision ID: 0001_auth
Revises:
Create Date: 2026-12-07
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0001_auth"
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
        "AUTH_USERS",
        sa.Column("user_id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(32), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="USER"),
        sa.Column("account_status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", DT6, nullable=False, server_default=_now_default()),
        sa.CheckConstraint("role IN ('USER','MODERATOR','ADMIN')", name="ck_auth_user_role"),
        sa.CheckConstraint(
            "account_status IN ('ACTIVE','SUSPENDED','DELETED')", name="ck_auth_user_status"
        ),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_AUTH_USERS_email", "AUTH_USERS", ["email"], unique=True)
    op.create_index("ix_AUTH_USERS_username", "AUTH_USERS", ["username"], unique=True)

    op.create_table(
        "REFRESH_TOKENS",
        sa.Column("token_id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("user_id", BigInt, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", DT6, nullable=False),
        sa.Column("revoked_at", DT6, nullable=True),
        sa.Column("replaced_by_token_hash", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("created_at", DT6, nullable=False, server_default=_now_default()),
        sa.ForeignKeyConstraint(["user_id"], ["AUTH_USERS.user_id"], ondelete="CASCADE"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_REFRESH_TOKENS_token_hash", "REFRESH_TOKENS", ["token_hash"], unique=True)
    op.create_index("ix_refresh_tokens_user_active", "REFRESH_TOKENS", ["user_id", "revoked_at"])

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
    op.drop_index("ix_refresh_tokens_user_active", table_name="REFRESH_TOKENS")
    op.drop_index("ix_REFRESH_TOKENS_token_hash", table_name="REFRESH_TOKENS")
    op.drop_table("REFRESH_TOKENS")
    op.drop_index("ix_AUTH_USERS_username", table_name="AUTH_USERS")
    op.drop_index("ix_AUTH_USERS_email", table_name="AUTH_USERS")
    op.drop_table("AUTH_USERS")
