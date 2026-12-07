"""Login lock columns on users, and the reset_requests and reset_links tables.

Revision ID: 0002_login_lock_and_resets
Revises: 0001_initial
Create Date: 2026-12-07

Deliberately no batch_alter_table on users: a batch rebuild drops the table, which fails
with foreign keys on as soon as one booking exists. Plain ADD/DROP COLUMN keeps every row.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_login_lock_and_resets"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("users", sa.Column("locked_at", sa.DateTime(), nullable=True))

    op.create_table(
        "reset_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=8), server_default="open", nullable=False),
        sa.CheckConstraint("status IN ('open', 'done')", name="ck_reset_requests_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_reset_requests_user_open",
        "reset_requests",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "ix_reset_requests_status_requested", "reset_requests", ["status", "requested_at"]
    )

    op.create_table(
        "reset_links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("replaced_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "expires_at > created_at", name="ck_reset_links_expires_after_created"
        ),
        sa.CheckConstraint(
            "used_at IS NULL OR replaced_at IS NULL", name="ck_reset_links_used_or_replaced"
        ),
        sa.ForeignKeyConstraint(["request_id"], ["reset_requests.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_reset_links_token_hash"),
        sa.UniqueConstraint("request_id", name="uq_reset_links_request"),
    )
    op.create_index(
        "uq_reset_links_user_current",
        "reset_links",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("used_at IS NULL AND replaced_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_reset_links_user_current", table_name="reset_links")
    op.drop_table("reset_links")
    op.drop_index("ix_reset_requests_status_requested", table_name="reset_requests")
    op.drop_index("uq_reset_requests_user_open", table_name="reset_requests")
    op.drop_table("reset_requests")
    op.drop_column("users", "locked_at")
    op.drop_column("users", "failed_logins")
