"""Initial schema: users, labs, slots, bookings, closures.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_number", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_admin", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_number", name="uq_users_student_number"),
    )
    op.create_table(
        "labs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("seats", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("seats > 0", name="ck_labs_seats_positive"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_labs_name"),
    )
    op.create_table(
        "slots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lab_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(), nullable=False),
        sa.Column("end_time", sa.DateTime(), nullable=False),
        sa.CheckConstraint("end_time > start_time", name="ck_slots_end_after_start"),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_id", "start_time", name="uq_slots_lab_start"),
    )
    op.create_index("ix_slots_start_time", "slots", ["start_time"])
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("cancelled_by", sa.String(length=16), nullable=True),
        sa.CheckConstraint(
            "cancelled_by IS NULL OR cancelled_by IN ('student', 'admin')",
            name="ck_bookings_cancelled_by",
        ),
        sa.CheckConstraint(
            "(cancelled_at IS NULL) = (cancelled_by IS NULL)",
            name="ck_bookings_cancel_consistent",
        ),
        sa.ForeignKeyConstraint(["slot_id"], ["slots.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_bookings_user_slot_active",
        "bookings",
        ["user_id", "slot_id"],
        unique=True,
        sqlite_where=sa.text("cancelled_at IS NULL"),
    )
    op.create_index("ix_bookings_slot_active", "bookings", ["slot_id", "cancelled_at"])
    op.create_index("ix_bookings_user_active", "bookings", ["user_id", "cancelled_at"])
    op.create_table(
        "closures",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lab_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_id", "date", name="uq_closures_lab_date"),
    )


def downgrade() -> None:
    op.drop_table("closures")
    op.drop_index("ix_bookings_user_active", table_name="bookings")
    op.drop_index("ix_bookings_slot_active", table_name="bookings")
    op.drop_index("uq_bookings_user_slot_active", table_name="bookings")
    op.drop_table("bookings")
    op.drop_index("ix_slots_start_time", table_name="slots")
    op.drop_table("slots")
    op.drop_table("labs")
    op.drop_table("users")
