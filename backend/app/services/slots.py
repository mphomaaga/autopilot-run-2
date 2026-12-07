"""Slot get-or-create and free seats (rules 5.1, 5.2, 5.4, 5.8, 5.12, 5.18, 5.20)."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.api.schemas import Lab as LabSchema
from app.api.schemas import Slot as SlotSchema
from app.api.schemas import SlotDay
from app.models import Booking, Lab, Slot
from app.services import timeutils
from app.services.common import get_active_lab, is_lab_closed, write_lock

SLOT_LENGTH = timedelta(hours=1)


def list_active_labs(db: Session) -> list[Lab]:
    """Active labs ordered by name (rule 5.18)."""
    return list(db.scalars(select(Lab).where(Lab.is_active.is_(True)).order_by(Lab.name, Lab.id)))


def _slots_on(db: Session, lab_id: int, d: date) -> list[Slot]:
    start, end = timeutils.local_day_bounds(d)
    return list(
        db.scalars(
            select(Slot)
            .where(
                Slot.lab_id == lab_id,
                Slot.start_time >= timeutils.to_utc_naive(start),
                Slot.start_time < timeutils.to_utc_naive(end),
            )
            .order_by(Slot.start_time)
        )
    )


def get_or_create_slots(db: Session, lab_id: int, d: date) -> list[Slot]:
    """The slots of a lab on a local date, created the first time they are asked for.

    Safe to call twice at once: the write lock serialises callers, and `uq_slots_lab_start`
    stops duplicates anyway. A request that hits it rolls back and reads what is there.
    """
    wanted = [timeutils.to_utc_naive(s) for s in timeutils.slot_starts(d)]
    if not wanted:
        return []
    with write_lock:
        for _ in range(3):
            existing = _slots_on(db, lab_id, d)
            have = {s.start_time for s in existing}
            missing = [s for s in wanted if s not in have]
            if not missing:
                return existing
            db.add_all(
                Slot(lab_id=lab_id, start_time=s, end_time=s + SLOT_LENGTH) for s in missing
            )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
        return _slots_on(db, lab_id, d)


def slots_with_free_seats(
    db: Session, lab: Lab, slots: list[Slot], now: datetime
) -> list[SlotSchema]:
    """Each slot with `free_seats` (seats minus not-cancelled bookings) and `started`."""
    if not slots:
        return []
    counts = dict(
        db.execute(
            select(Booking.slot_id, func.count(Booking.id))
            .where(Booking.slot_id.in_([s.id for s in slots]), Booking.cancelled_at.is_(None))
            .group_by(Booking.slot_id)
        ).all()
    )
    now_naive = timeutils.to_utc_naive(now)
    return [
        SlotSchema(
            id=s.id,
            start_time=s.start_time,
            end_time=s.end_time,
            free_seats=max(0, lab.seats - counts.get(s.id, 0)),
            started=s.start_time <= now_naive,
        )
        for s in slots
    ]


def list_slot_day(db: Session, lab_id: int, d: date, now: datetime) -> SlotDay:
    lab = get_active_lab(db, lab_id)
    if not timeutils.in_window(d, now):
        raise AppError(
            422,
            "DATE_OUT_OF_WINDOW",
            "You can only look at today and the next 6 days.",
        )
    lab_schema = LabSchema.model_validate(lab)
    if is_lab_closed(db, lab.id, d):
        return SlotDay(lab=lab_schema, date=d, closed=True, slots=[])
    slots = get_or_create_slots(db, lab.id, d)
    return SlotDay(
        lab=lab_schema,
        date=d,
        closed=False,
        slots=slots_with_free_seats(db, lab, slots, now),
    )
