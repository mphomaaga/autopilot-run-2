"""POST /bookings, DELETE /bookings/{booking_id}, GET /me/bookings. Students only."""

from datetime import datetime

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_db, get_now, require_student
from app.models import User
from app.services import bookings as bookings_service

router = APIRouter(tags=["bookings"])


@router.post("/bookings", status_code=201, response_model=schemas.Booking)
def create_booking(
    body: schemas.BookingCreate,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> schemas.Booking:
    return bookings_service.create_booking(db, user, body.slot_id, now)


@router.delete("/bookings/{booking_id}", status_code=204)
def cancel_booking(
    booking_id: int = Path(ge=1),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> Response:
    bookings_service.cancel_booking(db, user, booking_id, now)
    return Response(status_code=204)


@router.get("/me/bookings", response_model=list[schemas.Booking])
def list_my_bookings(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> list[schemas.Booking]:
    return bookings_service.list_my_bookings(db, user, now)
