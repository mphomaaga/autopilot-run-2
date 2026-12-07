import type {
  AdminBookingDay,
  Booking,
  Closure,
  ErrorCode,
  Lab,
  LoginResponse,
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
  };
}
