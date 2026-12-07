from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.user import User


class ResetRequest(Base):
    """A locked student asking for a reset link. Rows are never deleted (US-10)."""

    __tablename__ = "reset_requests"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'done')", name="ck_reset_requests_status"),
        # One open request per student (rule 5.30).
        Index(
            "uq_reset_requests_user_open",
            "user_id",
            unique=True,
            sqlite_where=text("status = 'open'"),
        ),
        Index("ix_reset_requests_status_requested", "status", "requested_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(8), server_default="open", default="open")

    user: Mapped[User] = relationship()
