"""POST /auth/login."""

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_db, get_now
from app.services import auth as auth_service

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=schemas.LoginResponse)
def login(
    body: schemas.LoginRequest,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> schemas.LoginResponse:
    user = auth_service.authenticate(db, body.student_number, body.password)
    return schemas.LoginResponse(
        access_token=auth_service.create_access_token(user, now),
        token_type="bearer",
        user=schemas.User.model_validate(user),
    )
