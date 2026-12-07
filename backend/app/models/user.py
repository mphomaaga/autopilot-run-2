from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.booking import Booking


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("student_number", name="uq_users_student_number"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_number: Mapped[str] = mapped_column(String(32))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    # Wrong passwords in a row (rule 5.22); 3 on a locked account.
    failed_logins: Mapped[int] = mapped_column(server_default=text("0"), default=0)
    # UTC, naive. NULL = not locked. Nothing clears it by age (rule 5.23).
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    bookings: Mapped[list[Booking]] = relationship(back_populates="user")
