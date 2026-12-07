import { ApiError, RequestFailedError } from "./client";
import type { ErrorCode } from "./types";

const FALLBACKS: Record<ErrorCode, string> = {
  VALIDATION_ERROR: "Something in the request wasn't valid.",
  INVALID_CREDENTIALS: "Student number or password is incorrect.",
  NOT_AUTHENTICATED: "Please log in again.",
  STUDENT_ONLY: "Admins can't do this.",
  ADMIN_ONLY: "Only admins can do this.",
  NOT_OWNER: "That booking isn't yours.",
  ACCOUNT_LOCKED: "This account is locked. Request a reset link to set a new password.",
  ADMIN_ACCOUNT_LOCKED: "This account is locked. Ask whoever runs the server to unlock it.",
  LAB_NOT_FOUND: "That lab doesn't exist.",
  SLOT_NOT_FOUND: "That slot doesn't exist.",
  BOOKING_NOT_FOUND: "That booking doesn't exist.",
  RESET_REQUEST_NOT_FOUND: "Reset request not found.",
  RESET_LINK_INVALID: "This link is no longer valid. Ask an admin for a new one",
  SLOT_STARTED: "That slot has already started.",
  LAB_CLOSED: "That lab is closed on that date.",
  TIME_CONFLICT: "You already have a booking at that time.",
  DAILY_LIMIT_REACHED: "You can book at most 2 slots a day.",
  SLOT_FULL: "This slot is full.",
  BOOKING_ALREADY_CANCELLED: "That booking is already cancelled.",
  BOOKING_STARTED: "That booking has already started.",
  ALREADY_CLOSED: "That lab is already closed on that date.",
  ACCOUNT_NOT_LOCKED: "This account isn't locked. Try logging in.",
  RESET_REQUEST_DONE: "A link was already created for this request.",
  DATE_OUT_OF_WINDOW: "That date is outside the booking window.",
  DATE_IN_PAST: "That date is in the past.",
};

/** The message to show the user for an error: the API's `detail`, or a fallback per code. */
export function messageFor(error: unknown): string {
  if (error instanceof ApiError) {
    return error.detail || FALLBACKS[error.code] || "Something went wrong. Please try again.";
  }
  if (error instanceof RequestFailedError) return error.message;
  return "Something went wrong. Please try again.";
}
