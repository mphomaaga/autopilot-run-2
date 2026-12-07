"""FastAPI dependencies: database session, clock, current user and role checks."""

from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db import session_scope
from app.models import User
from app.services import auth as auth_service

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    yield from session_scope()


def get_now() -> datetime:
    """The server clock, timezone-aware UTC. Tests override this."""
    return datetime.now(timezone.utc)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError(401, "NOT_AUTHENTICATED", "Not authenticated.")
    user_id = auth_service.decode_token(credentials.credentials)
    user = db.get(User, user_id)
    if user is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Not authenticated.")
    return user


def require_student(user: User = Depends(get_current_user)) -> User:
    if user.is_admin:
        raise AppError(403, "STUDENT_ONLY", "Admins can't do this. Log in as a student.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise AppError(403, "ADMIN_ONLY", "Only admins can do this.")
    return user
