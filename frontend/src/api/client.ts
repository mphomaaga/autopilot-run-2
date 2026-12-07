import type {
  AdminBookingDay,
  Booking,
  Closure,
  ErrorCode,
  Lab,
  LoginResponse,
  ResetLink,
  ResetRequest,
  ResetRequestReceipt,
  SlotDay,
} from "./types";

/** An error response from the API: `{detail, code}` plus the HTTP status. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: ErrorCode;
  readonly detail: string;

  constructor(status: number, code: ErrorCode, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

/** A request that never produced an API error body: network down, or a reply that isn't JSON. */
export class RequestFailedError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RequestFailedError";
  }
}

/**
 * One method per operation in docs/api.yaml (except /health). The caller's identity comes
 * from the session token (see auth/session.ts), so the methods don't take a token.
 */
export interface ApiClient {
  login(studentNumber: string, password: string): Promise<LoginResponse>;
  listLabs(): Promise<Lab[]>;
  listSlots(labId: number, date: string): Promise<SlotDay>;
  createBooking(slotId: number): Promise<Booking>;
  cancelBooking(bookingId: number): Promise<void>;
  listMyBookings(): Promise<Booking[]>;
  adminListBookings(labId: number, date: string): Promise<AdminBookingDay>;
  closeLab(labId: number, date: string): Promise<Closure>;
  /** No login needed. A locked student asks for a reset link (US-10). */
  requestResetLink(studentNumber: string): Promise<ResetRequestReceipt>;
  /** No login needed. Resolves if the link is valid; rejects with RESET_LINK_INVALID if not. */
  checkResetLink(token: string): Promise<void>;
  /** No login needed. Sets a new password with a reset link and unlocks the account. */
  resetPassword(token: string, newPassword: string): Promise<void>;
  /** Admins only: the open reset requests, oldest first. */
  adminListResetRequests(): Promise<ResetRequest[]>;
  /** Admins only: creates the one-time link from an open request. */
  createResetLink(requestId: number): Promise<ResetLink>;
}

let unauthenticatedHandler: (() => void) | null = null;

/** The auth context registers here to clear the session on any 401 NOT_AUTHENTICATED. */
export function setUnauthenticatedHandler(handler: (() => void) | null): void {
  unauthenticatedHandler = handler;
}

/** Wraps a client so a 401 NOT_AUTHENTICATED from any call triggers the registered handler. */
export function withUnauthenticatedHandling(inner: ApiClient): ApiClient {
  const guard = async <T>(call: () => Promise<T>): Promise<T> => {
    try {
      return await call();
    } catch (error) {
      if (error instanceof ApiError && error.code === "NOT_AUTHENTICATED") {
        unauthenticatedHandler?.();
      }
      throw error;
    }
  };
  return {
    login: (n, p) => guard(() => inner.login(n, p)),
    listLabs: () => guard(() => inner.listLabs()),
    listSlots: (labId, date) => guard(() => inner.listSlots(labId, date)),
    createBooking: (slotId) => guard(() => inner.createBooking(slotId)),
    cancelBooking: (id) => guard(() => inner.cancelBooking(id)),
    listMyBookings: () => guard(() => inner.listMyBookings()),
    adminListBookings: (labId, date) => guard(() => inner.adminListBookings(labId, date)),
    closeLab: (labId, date) => guard(() => inner.closeLab(labId, date)),
    requestResetLink: (n) => guard(() => inner.requestResetLink(n)),
    checkResetLink: (t) => guard(() => inner.checkResetLink(t)),
    resetPassword: (t, p) => guard(() => inner.resetPassword(t, p)),
    adminListResetRequests: () => guard(() => inner.adminListResetRequests()),
    createResetLink: (id) => guard(() => inner.createResetLink(id)),
  };
}
