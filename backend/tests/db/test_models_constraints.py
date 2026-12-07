"""The database itself refuses the rows docs/data-model.md says it refuses."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.models import Booking, Closure, Lab, Slot, User

START = datetime(2030, 1, 7, 6, 0)
NOW = datetime(2030, 1, 1, 12, 0)


def add_user(session, number="s0000001"):
    user = User(student_number=number, password_hash="x")
    session.add(user)
    session.commit()
    return user


def add_lab(session, name="Lab A", seats=30):
    lab = Lab(name=name, seats=seats)
    session.add(lab)
    session.commit()
    return lab


def add_slot(session, lab, start=START):
    slot = Slot(lab_id=lab.id, start_time=start, end_time=start + timedelta(hours=1))
    session.add(slot)
    session.commit()
    return slot


def book(session, user, slot, **kwargs):
    booking = Booking(user_id=user.id, slot_id=slot.id, created_at=NOW, **kwargs)
    session.add(booking)
    session.commit()
    return booking


def test_defaults_are_applied(session):
    user = add_user(session)
    lab = add_lab(session)
    assert user.is_admin is False
    assert lab.is_active is True


def test_booking_has_no_seat_or_computer_column(engine):
    columns = {c["name"] for c in inspect(engine).get_columns("bookings")}
    assert columns == {
        "id", "slot_id", "user_id", "created_at", "cancelled_at", "cancelled_by",
    }


def test_duplicate_student_number_refused(session):
    add_user(session, "s0000001")
    with pytest.raises(IntegrityError):
        add_user(session, "s0000001")


def test_lab_name_unique_and_seats_positive(session):
    add_lab(session, "Lab A")
    with pytest.raises(IntegrityError):
        add_lab(session, "Lab A")
    session.rollback()
    with pytest.raises(IntegrityError):
        add_lab(session, "Lab B", seats=0)


def test_second_slot_for_same_lab_and_start_refused(session):
    lab = add_lab(session)
    add_slot(session, lab)
    with pytest.raises(IntegrityError):
        add_slot(session, lab)


def test_same_start_in_another_lab_is_allowed(session):
    add_slot(session, add_lab(session, "Lab A"))
    add_slot(session, add_lab(session, "Lab B"))


def test_slot_must_end_after_it_starts(session):
    lab = add_lab(session)
    session.add(Slot(lab_id=lab.id, start_time=START, end_time=START))
    with pytest.raises(IntegrityError):
        session.commit()


def test_second_active_booking_for_same_student_and_slot_refused(session):
    user = add_user(session)
    slot = add_slot(session, add_lab(session))
    book(session, user, slot)
    with pytest.raises(IntegrityError):
        book(session, user, slot)


def test_booking_allowed_again_after_cancellation(session):
    user = add_user(session)
    slot = add_slot(session, add_lab(session))
    first = book(session, user, slot)
    first.cancelled_at = NOW
    first.cancelled_by = "student"
    session.commit()
    book(session, user, slot)
    # A cancelled row doesn't block more cancelled rows either.
    book(session, user, slot, cancelled_at=NOW, cancelled_by="admin")


def test_different_students_can_book_the_same_slot(session):
    slot = add_slot(session, add_lab(session))
    book(session, add_user(session, "s0000001"), slot)
    book(session, add_user(session, "s0000002"), slot)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"cancelled_at": NOW},
        {"cancelled_by": "student"},
    ],
    ids=["only-cancelled_at", "only-cancelled_by"],
)
def test_booking_with_only_one_cancel_column_refused(session, kwargs):
    user = add_user(session)
    slot = add_slot(session, add_lab(session))
    with pytest.raises(IntegrityError):
        book(session, user, slot, **kwargs)


def test_cancelled_by_must_be_student_or_admin(session):
    user = add_user(session)
    slot = add_slot(session, add_lab(session))
    with pytest.raises(IntegrityError):
        book(session, user, slot, cancelled_at=NOW, cancelled_by="nobody")


def test_second_closure_for_same_lab_and_date_refused(session):
    lab = add_lab(session)
    session.add(Closure(lab_id=lab.id, date=date(2030, 1, 8), created_at=NOW))
    session.commit()
    session.add(Closure(lab_id=lab.id, date=date(2030, 1, 8), created_at=NOW))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    # Another date is fine.
    session.add(Closure(lab_id=lab.id, date=date(2030, 1, 9), created_at=NOW))
    session.commit()


def test_broken_foreign_keys_refused(session):
    session.add(Slot(lab_id=999, start_time=START, end_time=START + timedelta(hours=1)))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Booking(user_id=999, slot_id=999, created_at=NOW))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Closure(lab_id=999, date=date(2030, 1, 8), created_at=NOW))
    with pytest.raises(IntegrityError):
        session.commit()


def test_referenced_rows_cannot_be_deleted(session):
    user = add_user(session)
    lab = add_lab(session)
    slot = add_slot(session, lab)
    book(session, user, slot)
    session.delete(user)
    with pytest.raises(IntegrityError):
        session.commit()


def test_relationships(session):
    user = add_user(session)
    lab = add_lab(session)
    slot = add_slot(session, lab)
    booking = book(session, user, slot)
    assert booking.user is user and booking.slot is slot
    assert slot.lab is lab
    assert user.bookings == [booking]
    assert lab.slots == [slot] and slot.bookings == [booking]
