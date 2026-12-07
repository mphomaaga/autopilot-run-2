from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.reset_request import ResetRequest
    from app.models.user import User


class ResetLink(Base):
    """A reset link an admin created (US-11). Only the token's hash is stored."""

    __tablename__ = "reset_links"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_reset_links_token_hash"),
        UniqueConstraint("request_id", name="uq_reset_links_request"),
        # At most one link per student can still work (rule 5.32).
        Index(
            "uq_reset_links_user_current",
            "user_id",
            unique=True,
            sqlite_where=text("used_at IS NULL AND replaced_at IS NULL"),
        ),
        CheckConstraint(
            "expires_at > created_at", name="ck_reset_links_expires_after_created"
        ),
        CheckConstraint(
            "used_at IS NULL OR replaced_at IS NULL", name="ck_reset_links_used_or_replaced"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("reset_requests.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64))
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    request: Mapped[ResetRequest] = relationship()
    user: Mapped[User] = relationship(foreign_keys=[user_id])
