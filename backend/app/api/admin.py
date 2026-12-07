"""Admin endpoints: bookings, lab closures and password reset requests."""

import datetime as dt

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_db, get_now, require_admin
from app.models import User
from app.services import admin as admin_service
from app.services import resets as resets_service

router = APIRouter(tags=["admin"])


@router.get("/admin/bookings", response_model=schemas.AdminBookingDay)
def admin_list_bookings(
    lab_id: int = Query(ge=1),
    date: dt.date = Query(),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> schemas.AdminBookingDay:
    return admin_service.list_bookings(db, lab_id, date)


@router.post("/admin/labs/{lab_id}/closures", status_code=201, response_model=schemas.Closure)
def close_lab(
    body: schemas.ClosureCreate,
    lab_id: int = Path(ge=1),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    now: dt.datetime = Depends(get_now),
) -> schemas.Closure:
    return admin_service.close_lab(db, lab_id, body.date, now)


@router.get("/admin/reset-requests", response_model=list[schemas.ResetRequest])
def admin_list_reset_requests(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[schemas.ResetRequest]:
    return resets_service.list_open_requests(db)


@router.post(
    "/admin/reset-requests/{request_id}/link", status_code=201, response_model=schemas.ResetLink
)
def create_reset_link(
    request_id: int = Path(ge=1),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    now: dt.datetime = Depends(get_now),
) -> schemas.ResetLink:
    return resets_service.create_link(db, request_id, admin, now)
