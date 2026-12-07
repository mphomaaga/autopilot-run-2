import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_current_user, get_db, get_now
from app.models import User
from app.services import slots as slots_service

router = APIRouter()


@router.get("/labs", response_model=list[schemas.Lab])
def list_labs(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    return slots_service.list_active_labs(db)


@router.get("/labs/{lab_id}/slots", response_model=schemas.SlotDay)
def list_slots(
    lab_id: int,
    date: dt.date = Query(...),
    db: Session = Depends(get_db),
    now: dt.datetime = Depends(get_now),
    _user: User = Depends(get_current_user),
):
    return slots_service.list_slot_day(db, lab_id, date, now)
