from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.closure import Closure
    from app.models.slot import Slot


class Lab(Base):
    __tablename__ = "labs"
    __table_args__ = (
        UniqueConstraint("name", name="uq_labs_name"),
        CheckConstraint("seats > 0", name="ck_labs_seats_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64))
    seats: Mapped[int]
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true(), default=True)

    slots: Mapped[list[Slot]] = relationship(back_populates="lab")
    closures: Mapped[list[Closure]] = relationship(back_populates="lab")
