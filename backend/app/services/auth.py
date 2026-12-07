"""Login and JWTs."""

from datetime import datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.api.errors import AppError
from app.models import User
from app.passwords import hash_password, verify_password
from app.services.common import write_lock
from app.services.timeutils import to_utc_naive

MAX_FAILED_LOGINS = 3
STUDENT_LOCKED_DETAIL = "This account is locked. Request a reset link to set a new password."
ADMIN_LOCKED_DETAIL = "This account is locked. Ask whoever runs the server to unlock it."

_dummy_hash: str | None = None


def _invalid_credentials() -> AppError:
    return AppError(401, "INVALID_CREDENTIALS", "Student number or password is incorrect.")


def _not_authenticated() -> AppError:
    return AppError(401, "NOT_AUTHENTICATED", "Not authenticated.")


def _account_locked(user: User) -> AppError:
    if user.is_admin:
        return AppError(403, "ADMIN_ACCOUNT_LOCKED", ADMIN_LOCKED_DETAIL)
    return AppError(403, "ACCOUNT_LOCKED", STUDENT_LOCKED_DETAIL)


def authenticate(db: Session, student_number: str, password: str, now: datetime) -> User:
    """The user for a student number and password (US-1, US-9; rules 5.22, 5.23, 5.27, 5.29).

    Unknown number: 401 INVALID_CREDENTIALS, nothing counted. Locked account: 403, even with
    the right password. Wrong password: the count goes up, and the third one locks the account
    and gets the locked response. A correct password sets the count back to 0.

    Argon2 runs outside ``write_lock``. The row is re-read inside it before the count is
    checked and saved, so parallel wrong passwords can't get past the limit.
    """
    global _dummy_hash
    user = db.scalar(select(User).where(User.student_number == student_number.strip()))
    if user is None:
        # Hash-check anyway so an unknown number takes as long as a wrong password.
        if _dummy_hash is None:
            _dummy_hash = hash_password("not-a-real-password")
        verify_password(password, _dummy_hash)
        raise _invalid_credentials()
    if user.locked_at is not None:
        raise _account_locked(user)
    correct = verify_password(password, user.password_hash)
    with write_lock:
        db.refresh(user)  # the account may have been locked while we hashed
        if user.locked_at is not None:
            raise _account_locked(user)
        if correct:
            if user.failed_logins != 0:
                user.failed_logins = 0
                db.commit()
            return user
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.locked_at = to_utc_naive(now)
        # Commit before raising, or the count is lost when the session closes.
        db.commit()
        if user.locked_at is not None:
            raise _account_locked(user)
    raise _invalid_credentials()


def create_access_token(user: User, now: datetime) -> str:
    claims = {
        "sub": str(user.id),
        "is_admin": user.is_admin,
        "exp": now + timedelta(minutes=config.JWT_EXPIRES_MINUTES),
    }
    return jwt.encode(claims, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> int:
    """The user id in a token. Any problem is 401 NOT_AUTHENTICATED."""
    try:
        claims = jwt.decode(
            token,
            config.JWT_SECRET,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return int(claims["sub"])
    except (jwt.PyJWTError, ValueError, TypeError):
        raise _not_authenticated() from None
