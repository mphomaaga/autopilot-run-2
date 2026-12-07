"""Create, cancel and list a student's bookings (US-3, US-4, US-5; rules 5.4-5.12, 5.15, 5.16)."""

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.errors import AppError
from app.models import Booking, Slot, User
from app.services import common, timeutils

MAX_BOOKINGS_PER_DAY = 2


def to_schema(booking: Booking, slot: Slot) -> schemas.Booking:
    """The API shape of a booking."""
    return schemas.Booking(
        id=booking.id,
        status=common.booking_status(booking),
        lab=schemas.LabRef(id=slot.lab.id, name=slot.lab.name),
        slot=schemas.SlotTime(
            id=slot.id,
            start_time=timeutils.from_db(slot.start_time),
            end_time=timeutils.from_db(slot.end_time),
        ),
        created_at=timeutils.from_db(booking.created_at),
        cancelled_at=(
            timeutils.from_db(booking.cancelled_at) if booking.cancelled_at is not None else None
        ),
    )


def create_booking(db: Session, user: User, slot_id: int, now: datetime) -> schemas.Booking:
    """Book one seat in a slot. The checks run in the order of docs/api.yaml."""
    with common.write_lock:
        try:
            return _create_booking(db, user, slot_id, now)
        except IntegrityError:
            db.rollback()
            raise AppError(
                409, "TIME_CONFLICT", "You already have a booking at this time."
            ) from None
        except Exception:
            db.rollback()
            raise


def _create_booking(db: Session, user: User, slot_id: int, now: datetime) -> schemas.Booking:
    slot = db.get(Slot, slot_id)
    if slot is None:
        raise AppError(404, "SLOT_NOT_FOUND", "Slot not found.")
    lab = common.get_active_lab(db, slot.lab_id)

    start = timeutils.from_db(slot.start_time)
    if start <= now:
        raise AppError(409, "SLOT_STARTED", "This slot has already started.")

    slot_date = start.astimezone(timeutils.TZ).date()
    if not timeutils.in_window(slot_date, now):
        raise AppError(
            422, "DATE_OUT_OF_WINDOW", "You can only book from today up to 6 days ahead."
        )

    if common.is_lab_closed(db, lab.id, slot_date):
        raise AppError(409, "LAB_CLOSED", "This lab is closed on that date.")

    same_time = db.scalar(
        select(Booking.id)
        .join(Slot, Booking.slot_id == Slot.id)
        .where(
            Booking.user_id == user.id,
            Booking.cancelled_at.is_(None),
            Slot.start_time == slot.start_time,
        )
        .limit(1)
    )
    if same_time is not None:
        raise AppError(409, "TIME_CONFLICT", "You already have a booking at this time.")

    day_start, day_end = (timeutils.to_utc_naive(b) for b in timeutils.local_day_bounds(slot_date))
    on_day = (
        db.scalar(
            select(func.count(Booking.id))
            .join(Slot, Booking.slot_id == Slot.id)
            .where(
                Booking.user_id == user.id,
                Booking.cancelled_at.is_(None),
                Slot.start_time >= day_start,
                Slot.start_time < day_end,
            )
        )
        or 0
    )
    if on_day >= MAX_BOOKINGS_PER_DAY:
        raise AppError(409, "DAILY_LIMIT_REACHED", "You can book at most 2 slots per day.")

    if common.active_booking_count(db, slot.id) >= lab.seats:
        raise AppError(409, "SLOT_FULL", "This slot is full.")

    booking = Booking(slot_id=slot.id, user_id=user.id, created_at=timeutils.to_utc_naive(now))
    db.add(booking)
    db.commit()
    return to_schema(booking, slot)


def cancel_booking(db: Session, user: User, booking_id: int, now: datetime) -> None:
    """Cancel the caller's own booking before it starts."""
    with common.write_lock:
        try:
            _cancel_booking(db, user, booking_id, now)
        except Exception:
            db.rollback()
            raise


def _cancel_booking(db: Session, user: User, booking_id: int, now: datetime) -> None:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise AppError(404, "BOOKING_NOT_FOUND", "Booking not found.")
    if booking.user_id != user.id:
        raise AppError(403, "NOT_OWNER", "This booking belongs to someone else.")
    if booking.cancelled_at is not None:
        raise AppError(409, "BOOKING_ALREADY_CANCELLED", "This booking is already cancelled.")
    if timeutils.from_db(booking.slot.start_time) <= now:
        raise AppError(409, "BOOKING_STARTED", "This booking has already started.")
    booking.cancelled_at = timeutils.to_utc_naive(now)
    booking.cancelled_by = "student"
    db.commit()


def list_my_bookings(db: Session, user: User, now: datetime) -> list[schemas.Booking]:
    """Upcoming bookings (slot not over), without the ones the student cancelled."""
    rows = db.execute(
        select(Booking, Slot)
        .join(Slot, Booking.slot_id == Slot.id)
        .where(
            Booking.user_id == user.id,
            Slot.end_time > timeutils.to_utc_naive(now),
            or_(Booking.cancelled_at.is_(None), Booking.cancelled_by == "admin"),
        )
        .order_by(Slot.start_time, Booking.id)
    ).all()
    return [to_schema(booking, slot) for booking, slot in rows]
