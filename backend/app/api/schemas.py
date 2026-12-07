"""Pydantic models for every schema in docs/api.yaml. Field names are exact."""

import datetime as dt
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer


def _format_utc(value: dt.datetime) -> str:
    """YYYY-MM-DDTHH:MM:SSZ. A naive value is taken to be UTC (the database stores naive UTC)."""
    if value.tzinfo is not None:
        value = value.astimezone(dt.timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


UTCDateTime = Annotated[dt.datetime, PlainSerializer(_format_utc, return_type=str)]


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    NOT_AUTHENTICATED = "NOT_AUTHENTICATED"
    STUDENT_ONLY = "STUDENT_ONLY"
    ADMIN_ONLY = "ADMIN_ONLY"
    NOT_OWNER = "NOT_OWNER"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ADMIN_ACCOUNT_LOCKED = "ADMIN_ACCOUNT_LOCKED"
    LAB_NOT_FOUND = "LAB_NOT_FOUND"
    SLOT_NOT_FOUND = "SLOT_NOT_FOUND"
    BOOKING_NOT_FOUND = "BOOKING_NOT_FOUND"
    RESET_REQUEST_NOT_FOUND = "RESET_REQUEST_NOT_FOUND"
    RESET_LINK_INVALID = "RESET_LINK_INVALID"
    SLOT_STARTED = "SLOT_STARTED"
    LAB_CLOSED = "LAB_CLOSED"
    TIME_CONFLICT = "TIME_CONFLICT"
    DAILY_LIMIT_REACHED = "DAILY_LIMIT_REACHED"
    SLOT_FULL = "SLOT_FULL"
    BOOKING_ALREADY_CANCELLED = "BOOKING_ALREADY_CANCELLED"
    BOOKING_STARTED = "BOOKING_STARTED"
    ALREADY_CLOSED = "ALREADY_CLOSED"
    ACCOUNT_NOT_LOCKED = "ACCOUNT_NOT_LOCKED"
    RESET_REQUEST_DONE = "RESET_REQUEST_DONE"
    DATE_OUT_OF_WINDOW = "DATE_OUT_OF_WINDOW"
    DATE_IN_PAST = "DATE_IN_PAST"


class ResetRequestStatus(StrEnum):
    open = "open"
    done = "done"


class BookingStatus(StrEnum):
    active = "active"
    cancelled_by_student = "cancelled_by_student"
    cancelled_by_admin = "cancelled_by_admin"


class Error(BaseModel):
    detail: str
    code: ErrorCode


class LoginRequest(BaseModel):
    student_number: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class User(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_number: str
    is_admin: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: User


class Lab(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    seats: int = Field(ge=1)


class LabRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class SlotTime(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    start_time: UTCDateTime
    end_time: UTCDateTime


class Slot(SlotTime):
    free_seats: int = Field(ge=0)
    started: bool


class SlotDay(BaseModel):
    lab: Lab
    date: dt.date
    closed: bool
    slots: list[Slot] = Field(max_length=10)


class BookingCreate(BaseModel):
    slot_id: int = Field(ge=1)


class Booking(BaseModel):
    id: int
    status: BookingStatus
    lab: LabRef
    slot: SlotTime
    created_at: UTCDateTime
    cancelled_at: UTCDateTime | None


class AdminBooking(BaseModel):
    id: int
    status: BookingStatus
    student_number: str
    slot: SlotTime
    created_at: UTCDateTime
    cancelled_at: UTCDateTime | None


class AdminBookingDay(BaseModel):
    lab: Lab
    date: dt.date
    closed: bool
    bookings: list[AdminBooking]


class ClosureCreate(BaseModel):
    date: dt.date


class Closure(BaseModel):
    id: int
    lab_id: int
    date: dt.date
    cancelled_bookings: int = Field(ge=0)


class ResetRequestCreate(BaseModel):
    student_number: str = Field(min_length=1, max_length=32)


class ResetRequestReceipt(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: ResetRequestStatus
    requested_at: UTCDateTime


class ResetRequest(BaseModel):
    id: int
    student_number: str
    status: ResetRequestStatus
    requested_at: UTCDateTime


class ResetLink(BaseModel):
    student_number: str
    token: str
    expires_at: UTCDateTime


class ResetLinkCheck(BaseModel):
    token: str = Field(min_length=1)


class PasswordReset(BaseModel):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)
