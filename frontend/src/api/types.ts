// Types for every schema in docs/api.yaml (except the /health response), with the same field names.
// Timestamps are UTC strings like "2026-12-08T06:00:00Z"; dates are "YYYY-MM-DD" in Africa/Johannesburg.

export type ErrorCode =
  | "VALIDATION_ERROR"
  | "INVALID_CREDENTIALS"
  | "NOT_AUTHENTICATED"
  | "STUDENT_ONLY"
  | "ADMIN_ONLY"
  | "NOT_OWNER"
  | "ACCOUNT_LOCKED"
  | "ADMIN_ACCOUNT_LOCKED"
  | "LAB_NOT_FOUND"
  | "SLOT_NOT_FOUND"
  | "BOOKING_NOT_FOUND"
  | "RESET_REQUEST_NOT_FOUND"
  | "RESET_LINK_INVALID"
  | "SLOT_STARTED"
  | "LAB_CLOSED"
  | "TIME_CONFLICT"
  | "DAILY_LIMIT_REACHED"
  | "SLOT_FULL"
  | "BOOKING_ALREADY_CANCELLED"
  | "BOOKING_STARTED"
  | "ALREADY_CLOSED"
  | "ACCOUNT_NOT_LOCKED"
  | "RESET_REQUEST_DONE"
  | "DATE_OUT_OF_WINDOW"
  | "DATE_IN_PAST";

export interface ErrorBody {
  detail: string;
  code: ErrorCode;
}

export interface LoginRequest {
  student_number: string;
  password: string;
}

export interface User {
  id: number;
  student_number: string;
  is_admin: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export interface Lab {
  id: number;
  name: string;
  seats: number;
}

export interface LabRef {
  id: number;
  name: string;
}

export interface SlotTime {
  id: number;
  start_time: string;
  end_time: string;
}

export interface Slot extends SlotTime {
  free_seats: number;
  started: boolean;
}

export interface SlotDay {
  lab: Lab;
  date: string;
  closed: boolean;
  slots: Slot[];
}

export interface BookingCreate {
  slot_id: number;
}

export type BookingStatus = "active" | "cancelled_by_student" | "cancelled_by_admin";

export interface Booking {
  id: number;
  status: BookingStatus;
  lab: LabRef;
  slot: SlotTime;
  created_at: string;
  cancelled_at: string | null;
}

export interface AdminBooking {
  id: number;
  status: BookingStatus;
  student_number: string;
  slot: SlotTime;
  created_at: string;
  cancelled_at: string | null;
}

export interface AdminBookingDay {
  lab: Lab;
  date: string;
  closed: boolean;
  bookings: AdminBooking[];
}

export interface ClosureCreate {
  date: string;
}

export interface Closure {
  id: number;
  lab_id: number;
  date: string;
  cancelled_bookings: number;
}

export interface ResetRequestCreate {
  student_number: string;
}

/** `open` until an admin creates a link from the request, then `done`. */
export type ResetRequestStatus = "open" | "done";

/** What the person asking sees: no ids, because they aren't logged in. */
export interface ResetRequestReceipt {
  status: ResetRequestStatus;
  requested_at: string;
}

/** A reset request as an admin sees it. */
export interface ResetRequest {
  id: number;
  student_number: string;
  status: ResetRequestStatus;
  requested_at: string;
}

/** The only response that ever carries the token. `expires_at` is 24 hours after creation. */
export interface ResetLink {
  student_number: string;
  token: string;
  expires_at: string;
}

export interface ResetLinkCheck {
  token: string;
}

export interface PasswordReset {
  token: string;
  new_password: string;
}
