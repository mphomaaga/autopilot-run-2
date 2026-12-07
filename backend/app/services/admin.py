"""Admin booking list and lab closures (US-6, US-7; rules 5.12-5.15)."""

from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.errors import AppError
from app.models import Booking, Closure, Slot, User
from app.services import timeutils
from app.services.common import booking_status, get_active_lab, is_lab_closed, write_lock


def _day_bounds_naive(d: date) -> tuple[datetime, datetime]:
    start, end = timeutils.local_day_bounds(d)
    return timeutils.to_utc_naive(start), timeutils.to_utc_naive(end)


def list_bookings(db: Session, lab_id: int, d: date) -> schemas.AdminBookingDay:
    """Every booking of the lab on the Johannesburg date `d`, in every status."""
    lab = get_active_lab(db, lab_id)
    start, end = _day_bounds_naive(d)
    rows = db.execute(
        select(Booking, Slot, User.student_number)
        .join(Slot, Booking.slot_id == Slot.id)
        .join(User, Booking.user_id == User.id)
        .where(Slot.lab_id == lab.id, Slot.start_time >= start, Slot.start_time < end)
        .order_by(Slot.start_time, Booking.created_at, Booking.id)
    ).all()
    return schemas.AdminBookingDay(
        lab=schemas.Lab.model_validate(lab),
        date=d,
        closed=is_lab_closed(db, lab.id, d),
        bookings=[
            schemas.AdminBooking(
                id=booking.id,
                status=booking_status(booking),
                student_number=student_number,
                slot=schemas.SlotTime.model_validate(slot),
                created_at=booking.created_at,
                cancelled_at=booking.cancelled_at,
            )
            for booking, slot, student_number in rows
        ],
    )


def close_lab(db: Session, lab_id: int, d: date, now: datetime) -> schemas.Closure:
    """Close the lab for `d` and cancel its not-cancelled bookings that day, in one commit."""
    lab = get_active_lab(db, lab_id)
    if d < timeutils.local_today(now):
        raise AppError(422, "DATE_IN_PAST", "You can't close a lab for a date in the past.")
    start, end = _day_bounds_naive(d)
    now_naive = timeutils.to_utc_naive(now)
    already = AppError(409, "ALREADY_CLOSED", "This lab is already closed on that date.")
    with write_lock:
        try:
            if is_lab_closed(db, lab.id, d):
                raise already
            closure = Closure(lab_id=lab.id, date=d, created_at=now_naive)
            db.add(closure)
            slot_ids = select(Slot.id).where(
                Slot.lab_id == lab.id, Slot.start_time >= start, Slot.start_time < end
            )
            result = db.execute(
                update(Booking)
                .where(Booking.slot_id.in_(slot_ids), Booking.cancelled_at.is_(None))
                .values(cancelled_at=now_naive, cancelled_by="admin")
            )
            cancelled = result.rowcount
            db.commit()
        except IntegrityError:
            db.rollback()
            raise already
        except Exception:
            db.rollback()
            raise
        return schemas.Closure(id=closure.id, lab_id=lab.id, date=d, cancelled_bookings=cancelled)
