"""Email verification, password reset and login lockout.

Revision ID: 0002_auth
Revises: 0001_auth
Create Date: 2026-12-07
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0002_auth"
down_revision = "0001_auth"
branch_labels = None
depends_on = None

BigInt = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
DT6 = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def _now_default() -> sa.TextClause:
    if op.get_context().dialect.name == "mysql":
        return sa.text("CURRENT_TIMESTAMP(6)")
    return sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    op.add_column(
        "AUTH_USERS",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "AUTH_USERS",
        sa.Column(
            "failed_login_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column("AUTH_USERS", sa.Column("locked_until", DT6, nullable=True))

    op.create_table(
        "EMAIL_TOKENS",
        sa.Column("token_id", BigInt, primary_key=True, autoincrement=True),
        sa.Column("user_id", BigInt, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("expires_at", DT6, nullable=False),
        sa.Column("consumed_at", DT6, nullable=True),
        sa.Column("created_at", DT6, nullable=False, server_default=_now_default()),
        sa.ForeignKeyConstraint(["user_id"], ["AUTH_USERS.user_id"], ondelete="CASCADE"),
        sa.CheckConstraint("purpose IN ('VERIFY','RESET')", name="ck_email_token_purpose"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_EMAIL_TOKENS_token_hash", "EMAIL_TOKENS", ["token_hash"], unique=True)
    op.create_index("ix_email_tokens_user_purpose", "EMAIL_TOKENS", ["user_id", "purpose"])


def downgrade() -> None:
    op.drop_index("ix_email_tokens_user_purpose", table_name="EMAIL_TOKENS")
    op.drop_index("ix_EMAIL_TOKENS_token_hash", table_name="EMAIL_TOKENS")
    op.drop_table("EMAIL_TOKENS")
    op.drop_column("AUTH_USERS", "locked_until")
    op.drop_column("AUTH_USERS", "failed_login_attempts")
    op.drop_column("AUTH_USERS", "email_verified")
