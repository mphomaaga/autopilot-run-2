import { getToken } from "../auth/session";
import { ApiError, RequestFailedError, withUnauthenticatedHandling } from "./client";
import type { ApiClient } from "./client";
import type {
  AdminBookingDay,
  Booking,
  Closure,
  ErrorBody,
  Lab,
  LoginResponse,
  ResetLink,
  ResetRequest,
  ResetRequestReceipt,
  SlotDay,
} from "./types";

const BASE = "/api";

function isErrorBody(value: unknown): value is ErrorBody {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as ErrorBody).detail === "string" &&
    typeof (value as ErrorBody).code === "string"
  );
}

function unexpected(status: number): RequestFailedError {
  return new RequestFailedError(
    `The server sent an unexpected response (status ${status}). Please try again.`,
  );
}

async function readJson(response: Response): Promise<unknown> {
  let text: string;
  try {
    text = await response.text();
  } catch {
    throw new RequestFailedError("Can't reach the server. Check your connection and try again.");
  }
  if (!text) return undefined;
  try {
    return JSON.parse(text);
  } catch {
    throw unexpected(response.status);
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  /** Login and the three reset calls a locked-out student makes go out without the bearer token. */
  auth?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, auth = true } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth) {
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new RequestFailedError("Can't reach the server. Check your connection and try again.");
  }

  if (response.status === 204) return undefined as T;

  const data = await readJson(response);
  if (!response.ok) {
    if (isErrorBody(data)) throw new ApiError(response.status, data.code, data.detail);
    throw unexpected(response.status);
  }
  if (data === undefined) throw unexpected(response.status);
  return data as T;
}

function query(params: Record<string, string | number>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) search.set(key, String(value));
  return `?${search.toString()}`;
}

/** The real API client: fetch on /api/..., same origin, bearer token on every call but login and the three reset calls a locked-out student makes. */
export function createHttpApi(): ApiClient {
  return withUnauthenticatedHandling({
    login: (studentNumber, password) =>
      request<LoginResponse>("/auth/login", {
        method: "POST",
        body: { student_number: studentNumber, password },
        auth: false,
      }),
    listLabs: () => request<Lab[]>("/labs"),
    listSlots: (labId, date) => request<SlotDay>(`/labs/${labId}/slots${query({ date })}`),
    createBooking: (slotId) =>
      request<Booking>("/bookings", { method: "POST", body: { slot_id: slotId } }),
    cancelBooking: (bookingId) => request<void>(`/bookings/${bookingId}`, { method: "DELETE" }),
    listMyBookings: () => request<Booking[]>("/me/bookings"),
    adminListBookings: (labId, date) =>
      request<AdminBookingDay>(`/admin/bookings${query({ lab_id: labId, date })}`),
    closeLab: (labId, date) =>
      request<Closure>(`/admin/labs/${labId}/closures`, { method: "POST", body: { date } }),
    requestResetLink: (studentNumber) =>
      request<ResetRequestReceipt>("/auth/reset-requests", {
        method: "POST",
        body: { student_number: studentNumber },
        auth: false,
      }),
    checkResetLink: (token) =>
      request<void>("/auth/reset-links/check", { method: "POST", body: { token }, auth: false }),
    resetPassword: (token, newPassword) =>
      request<void>("/auth/reset-password", {
        method: "POST",
        body: { token, new_password: newPassword },
        auth: false,
      }),
    adminListResetRequests: () => request<ResetRequest[]>("/admin/reset-requests"),
    createResetLink: (requestId) =>
      request<ResetLink>(`/admin/reset-requests/${requestId}/link`, { method: "POST" }),
  });
}
