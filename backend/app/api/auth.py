"""POST /auth/login and the password reset endpoints that need no login."""

from datetime import datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_db, get_now
from app.services import auth as auth_service
from app.services import resets as resets_service

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=schemas.LoginResponse)
def login(
    body: schemas.LoginRequest,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> schemas.LoginResponse:
    user = auth_service.authenticate(db, body.student_number, body.password, now)
    return schemas.LoginResponse(
        access_token=auth_service.create_access_token(user, now),
        token_type="bearer",
        user=schemas.User.model_validate(user),
    )


@router.post(
    "/auth/reset-requests",
    status_code=201,
    response_model=schemas.ResetRequestReceipt,
)
def request_reset_link(
    body: schemas.ResetRequestCreate,
    response: Response,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> schemas.ResetRequestReceipt:
    receipt, created = resets_service.request_reset(db, body.student_number, now)
    if not created:
        response.status_code = 200
    return receipt


@router.post("/auth/reset-links/check", status_code=204)
def check_reset_link(
    body: schemas.ResetLinkCheck,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> Response:
    resets_service.check_link(db, body.token, now)
    return Response(status_code=204)


@router.post("/auth/reset-password", status_code=204)
def reset_password(
    body: schemas.PasswordReset,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> Response:
    resets_service.reset_password(db, body.token, body.new_password, now)
    return Response(status_code=204)
