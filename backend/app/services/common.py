"""Queries and the write lock shared by the services."""

import threading
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.api.schemas import BookingStatus
from app.models import Booking, Closure, Lab

# One uvicorn worker; writes that check-then-insert hold this (docs/architecture.md).
write_lock = threading.Lock()


def get_active_lab(db: Session, lab_id: int) -> Lab:
    """The lab, or 404 LAB_NOT_FOUND if it doesn't exist or is inactive (rule 5.18)."""
    lab = db.get(Lab, lab_id)
    if lab is None or not lab.is_active:
        raise AppError(404, "LAB_NOT_FOUND", "Lab not found.")
    return lab


def is_lab_closed(db: Session, lab_id: int, d: date) -> bool:
    found = db.scalar(select(Closure.id).where(Closure.lab_id == lab_id, Closure.date == d))
    return found is not None


def active_booking_count(db: Session, slot_id: int) -> int:
    """Bookings of the slot that are not cancelled."""
    return (
        db.scalar(
            select(func.count(Booking.id)).where(
                Booking.slot_id == slot_id, Booking.cancelled_at.is_(None)
            )
        )
        or 0
    )


def booking_status(booking: Booking) -> BookingStatus:
    if booking.cancelled_at is None:
        return BookingStatus.active
    if booking.cancelled_by == "admin":
        return BookingStatus.cancelled_by_admin
    return BookingStatus.cancelled_by_student
