"""Login and JWTs."""

from datetime import datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.api.errors import AppError
from app.models import User
from app.passwords import hash_password, verify_password

_dummy_hash: str | None = None


def _invalid_credentials() -> AppError:
    return AppError(401, "INVALID_CREDENTIALS", "Student number or password is incorrect.")


def _not_authenticated() -> AppError:
    return AppError(401, "NOT_AUTHENTICATED", "Not authenticated.")


def authenticate(db: Session, student_number: str, password: str) -> User:
    """The user for a student number and password. Any failure is 401 INVALID_CREDENTIALS."""
    global _dummy_hash
    user = db.scalar(select(User).where(User.student_number == student_number.strip()))
    if user is None:
        # Hash-check anyway so an unknown number takes as long as a wrong password.
        if _dummy_hash is None:
            _dummy_hash = hash_password("not-a-real-password")
        verify_password(password, _dummy_hash)
        raise _invalid_credentials()
    if not verify_password(password, user.password_hash):
        raise _invalid_credentials()
    return user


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
