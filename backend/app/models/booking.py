from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.slot import Slot
    from app.models.user import User


class Booking(Base):
    """One seat in one slot. There is no seat or computer column (rule 5.4)."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(
            "cancelled_by IS NULL OR cancelled_by IN ('student', 'admin')",
            name="ck_bookings_cancelled_by",
        ),
        CheckConstraint(
            "(cancelled_at IS NULL) = (cancelled_by IS NULL)",
            name="ck_bookings_cancel_consistent",
        ),
        Index(
            "uq_bookings_user_slot_active",
            "user_id",
            "slot_id",
            unique=True,
            sqlite_where=text("cancelled_at IS NULL"),
        ),
        Index("ix_bookings_slot_active", "slot_id", "cancelled_at"),
        Index("ix_bookings_user_active", "user_id", "cancelled_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    cancelled_by: Mapped[str | None] = mapped_column(String(16), default=None)

    user: Mapped[User] = relationship(back_populates="bookings")
    slot: Mapped[Slot] = relationship(back_populates="bookings")
