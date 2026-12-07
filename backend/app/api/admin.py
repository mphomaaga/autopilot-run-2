"""GET /admin/bookings and POST /admin/labs/{lab_id}/closures."""

import datetime as dt

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_db, get_now, require_admin
from app.models import User
from app.services import admin as admin_service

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
