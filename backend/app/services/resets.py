"""Password reset requests, reset links and setting a new password (US-10, US-11, US-12).

Rules 5.24-5.27 and 5.30-5.34. The app sends nothing to anyone: the admin copies the link
and passes it on outside the app (rule 5.25).
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.errors import AppError
from app.models import ResetLink, ResetRequest, User
from app.passwords import hash_password
from app.services import timeutils
from app.services.common import write_lock

LINK_LIFETIME = timedelta(hours=24)

LINK_INVALID_DETAIL = "This link is no longer valid. Ask an admin for a new one"
ADMIN_LOCKED_DETAIL = "This account is locked. Ask whoever runs the server to unlock it."


def _link_invalid() -> AppError:
    return AppError(404, "RESET_LINK_INVALID", LINK_INVALID_DETAIL)


def _not_locked() -> AppError:
    return AppError(409, "ACCOUNT_NOT_LOCKED", "This account isn't locked. Try logging in.")


def _request_done() -> AppError:
    return AppError(409, "RESET_REQUEST_DONE", "A link was already created for this request.")


def hash_token(token: str) -> str:
    """SHA-256 of the token, lowercase hex. Only this is stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- Requests (US-10) ---------------------------------------------------------------


def _open_request(db: Session, user_id: int) -> ResetRequest | None:
    return db.scalar(
        select(ResetRequest).where(ResetRequest.user_id == user_id, ResetRequest.status == "open")
    )


def request_reset(
    db: Session, student_number: str, now: datetime
) -> tuple[schemas.ResetRequestReceipt, bool]:
    """Ask for a reset link. Returns the receipt and whether a new request was created."""
    number = student_number.strip()
    with write_lock:
        user = db.scalar(select(User).where(User.student_number == number))
        if user is not None:
            db.refresh(user)  # the lock may have changed while we waited
        if user is None or user.locked_at is None:
            raise _not_locked()
        if user.is_admin:
            raise AppError(403, "ADMIN_ACCOUNT_LOCKED", ADMIN_LOCKED_DETAIL)
        existing = _open_request(db, user.id)
        if existing is not None:
            return schemas.ResetRequestReceipt.model_validate(existing), False
        request = ResetRequest(
            user_id=user.id, requested_at=timeutils.to_utc_naive(now), status="open"
        )
        db.add(request)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = _open_request(db, user.id)
            if existing is None:
                raise
            return schemas.ResetRequestReceipt.model_validate(existing), False
        return schemas.ResetRequestReceipt.model_validate(request), True


def list_open_requests(db: Session) -> list[schemas.ResetRequest]:
    """Open requests from student accounts, oldest first."""
    rows = db.execute(
        select(ResetRequest, User.student_number)
        .join(User, ResetRequest.user_id == User.id)
        .where(ResetRequest.status == "open", User.is_admin.is_(False))
        .order_by(ResetRequest.requested_at, ResetRequest.id)
    ).all()
    return [
        schemas.ResetRequest(
            id=request.id,
            student_number=student_number,
            status=request.status,
            requested_at=request.requested_at,
        )
        for request, student_number in rows
    ]


# --- Links (US-11) ------------------------------------------------------------------


def create_link(db: Session, request_id: int, admin: User, now: datetime) -> schemas.ResetLink:
    """Create a one-time link from an open request. The token is returned only here."""
    now_naive = timeutils.to_utc_naive(now)
    with write_lock:
        request = db.get(ResetRequest, request_id)
        if request is not None:
            db.refresh(request)  # re-read inside the lock
        user = db.get(User, request.user_id) if request is not None else None
        if user is not None:
            db.refresh(user)
        if request is None or user is None or user.is_admin:
            raise AppError(404, "RESET_REQUEST_NOT_FOUND", "Reset request not found.")
        if request.status != "open":
            raise _request_done()
        token = secrets.token_urlsafe(32)
        expires_at = now_naive + LINK_LIFETIME
        # Earlier unused links stop working, even expired ones (rule 5.32). Flush first:
        # the partial unique index allows only one working link per student.
        db.execute(
            update(ResetLink)
            .where(
                ResetLink.user_id == user.id,
                ResetLink.used_at.is_(None),
                ResetLink.replaced_at.is_(None),
            )
            .values(replaced_at=now_naive)
        )
        db.flush()
        db.add(
            ResetLink(
                request_id=request.id,
                user_id=user.id,
                token_hash=hash_token(token),
                created_by_id=admin.id,
                created_at=now_naive,
                expires_at=expires_at,
            )
        )
        request.status = "done"
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise _request_done() from None
        return schemas.ResetLink(
            student_number=user.student_number,
            token=token,
            expires_at=expires_at,
        )


# --- Using a link (US-12) -----------------------------------------------------------


def _find_valid_link(db: Session, token: str, now_naive: datetime) -> ResetLink:
    """The link for a token, or 404 RESET_LINK_INVALID. Re-reads the rows from the database."""
    link = db.scalar(select(ResetLink).where(ResetLink.token_hash == hash_token(token)))
    if link is None:
        raise _link_invalid()
    db.refresh(link)
    user = db.get(User, link.user_id)
    if user is None:
        raise _link_invalid()
    db.refresh(user)
    if (
        link.used_at is not None
        or link.replaced_at is not None
        or now_naive >= link.expires_at
        or user.is_admin
    ):
        raise _link_invalid()
    return link


def check_link(db: Session, token: str, now: datetime) -> None:
    """Raises 404 RESET_LINK_INVALID unless the link can still be used. Changes nothing."""
    _find_valid_link(db, token, timeutils.to_utc_naive(now))


def reset_password(db: Session, token: str, new_password: str, now: datetime) -> None:
    """Set a new password, unlock the account and use up the link, in one transaction."""
    now_naive = timeutils.to_utc_naive(now)
    _find_valid_link(db, token, now_naive)  # cheap check first: no hashing for a dead link
    new_hash = hash_password(new_password)  # Argon2 is slow: outside the lock
    with write_lock:
        link = _find_valid_link(db, token, now_naive)
        user = db.get(User, link.user_id)
        user.password_hash = new_hash
        user.failed_logins = 0
        user.locked_at = None
        link.used_at = now_naive
        db.commit()
