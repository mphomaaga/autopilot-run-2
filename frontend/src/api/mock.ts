// An in-memory ApiClient that follows docs/api.yaml, including the booking, cancelling and
// closing rules and their error codes, and the wrong-password lock and reset-link flow. It
// uses the browser clock for "now". Bookings and closures live until the page is reloaded.
// The reset state (student passwords, wrong-password counts and locks, requests and links)
// is kept in sessionStorage under "lab-booking.mock-resets", because opening a reset link
// reloads the page: a link still works after a reload in the same tab, and closing the tab
// starts over. The admin's count and lock stay in memory, so a reload unlocks the admin (it
// stands in for re-running the account import). Without sessionStorage everything stays in
// memory.
//
// Accounts match backend/seed_data/accounts.sample.csv (docs/data-model.md):
// s0000001 ... s0000020 / student-pass, and admin01 / admin-pass.

import { getToken } from "../auth/session";
import {
  dateInJoburg,
  inWindow,
  isDateString,
  joburgHourToUtc,
  toApiTime,
  todayJoburg,
  weekday,
} from "../lib/time";
import { ApiError } from "./client";
import type { ApiClient } from "./client";
import type {
  AdminBooking,
  AdminBookingDay,
  Booking,
  BookingStatus,
  Closure,
  ErrorCode,
  Lab,
  LoginResponse,
  ResetLink,
  ResetRequest,
  ResetRequestReceipt,
  Slot,
  SlotDay,
  SlotTime,
  User,
} from "./types";

const HOUR_MS = 60 * 60 * 1000;
const MAX_FAILED_LOGINS = 3; // rule 5.22
const LINK_LIFETIME_MS = 24 * HOUR_MS; // rule 5.26
const MIN_PASSWORD_LENGTH = 8; // rule 5.33
const RESETS_STORAGE_KEY = "lab-booking.mock-resets";
const FIRST_SLOT_HOUR = 8; // Johannesburg time, 08:00 ... 17:00 (rules 5.1, 5.2)
const SLOTS_PER_DAY = 10;
const DAILY_LIMIT = 2; // rule 5.5
const TOKEN_PREFIX = "mock-token-";

interface MockUser extends User {
  password: string;
}
interface MockSlot {
  id: number;
  labId: number;
  start: Date;
}
interface MockBooking {
  id: number;
  slotId: number;
  userId: number;
  createdAt: Date;
  cancelledAt: Date | null;
  cancelledBy: "student" | "admin" | null;
}
interface MockClosure {
  id: number;
  labId: number;
  date: string;
}

interface MockResetRequest {
  id: number;
  userId: number;
  requestedAt: number; // ms since epoch
  status: "open" | "done";
}
interface MockResetLink {
  id: number;
  userId: number;
  token: string;
  createdAt: number;
  expiresAt: number;
  used: boolean;
}

/**
 * The reset state that survives a page reload (the mock keeps it in sessionStorage, because
 * opening a reset link reloads the page). It covers students only: the admin's wrong-password
 * count and lock stay in memory, so a reload stands in for re-running the account import.
 */
interface ResetState {
  passwords: Record<string, string>; // user id -> password set through a reset link
  failed: Record<string, number>; // user id -> wrong passwords in a row
  locked: number[]; // ids of locked students
  requests: MockResetRequest[];
  links: MockResetLink[];
  nextRequestId: number;
  nextLinkId: number;
}

function emptyResetState(): ResetState {
  return { passwords: {}, failed: {}, locked: [], requests: [], links: [], nextRequestId: 1, nextLinkId: 1 };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isResetState(value: unknown): value is ResetState {
  if (!isObject(value)) return false;
  return (
    isObject(value.passwords) &&
    isObject(value.failed) &&
    Array.isArray(value.locked) &&
    Array.isArray(value.requests) &&
    Array.isArray(value.links) &&
    isPositiveInt(value.nextRequestId) &&
    isPositiveInt(value.nextLinkId)
  );
}

function loadResetState(): ResetState {
  try {
    const raw = sessionStorage.getItem(RESETS_STORAGE_KEY);
    if (raw) {
      const data: unknown = JSON.parse(raw);
      if (isResetState(data)) return data;
    }
  } catch {
    // no sessionStorage, or unreadable: start empty and stay in memory
  }
  return emptyResetState();
}

function saveResetState(state: ResetState): void {
  try {
    sessionStorage.setItem(RESETS_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // no sessionStorage: the state lasts until the page reloads
  }
}

/** 32 random bytes as URL-safe base64 without padding: 43 characters, like the real API. */
function newToken(): string {
  const bytes = new Uint8Array(32);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fail(status: number, code: ErrorCode, detail: string): never {
  throw new ApiError(status, code, detail);
}

function isPositiveInt(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 1;
}

function requireInt(name: string, value: unknown): number {
  if (!isPositiveInt(value)) {
    fail(422, "VALIDATION_ERROR", `${name}: Input should be a valid integer, at least 1`);
  }
  return value;
}

function requireDate(name: string, value: unknown): string {
  if (typeof value !== "string" || !isDateString(value)) {
    fail(422, "VALIDATION_ERROR", `${name}: Input should be a valid date`);
  }
  return value;
}

export interface MockOptions {
  /** The clock. Defaults to the browser clock. */
  now?: () => Date;
  /** The caller's bearer token. Defaults to the session token. */
  getToken?: () => string | null;
}

export function createMockApi(options: MockOptions = {}): ApiClient {
  const now = options.now ?? (() => new Date());
  const currentToken = options.getToken ?? getToken;

  const labs: Lab[] = [
    { id: 1, name: "Lab A", seats: 30 },
    { id: 2, name: "Lab B", seats: 30 },
    { id: 3, name: "Lab C", seats: 30 },
  ];
  const users: MockUser[] = [];
  for (let i = 1; i <= 20; i++) {
    users.push({
      id: i,
      student_number: `s${String(i).padStart(7, "0")}`,
      password: "student-pass",
      is_admin: false,
    });
  }
  users.push({ id: 21, student_number: "admin01", password: "admin-pass", is_admin: true });

  const slots: MockSlot[] = [];
  const bookings: MockBooking[] = [];
  const closures: MockClosure[] = [];
  let nextSlotId = 1;
  let nextBookingId = 1;
  let nextClosureId = 1;

  const reset = loadResetState();
  // Admins are unlocked by re-running the import, which a page reload stands in for (rule 5.27).
  const adminFailed = new Map<number, number>();
  const adminLocked = new Set<number>();

  // ---- helpers ----

  function passwordOf(user: MockUser): string {
    return reset.passwords[String(user.id)] ?? user.password;
  }

  function isLocked(user: User): boolean {
    return user.is_admin ? adminLocked.has(user.id) : reset.locked.includes(user.id);
  }

  function setFailed(user: User, count: number): void {
    if (user.is_admin) adminFailed.set(user.id, count);
    else reset.failed[String(user.id)] = count;
  }

  function failedCount(user: User): number {
    return (user.is_admin ? adminFailed.get(user.id) : reset.failed[String(user.id)]) ?? 0;
  }

  function lock(user: User): void {
    if (user.is_admin) adminLocked.add(user.id);
    else if (!reset.locked.includes(user.id)) reset.locked.push(user.id);
  }

  function lockedError(user: User): never {
    return user.is_admin
      ? fail(403, "ADMIN_ACCOUNT_LOCKED", "This account is locked. Ask whoever runs the server to unlock it.")
      : fail(403, "ACCOUNT_LOCKED", "This account is locked. Request a reset link to set a new password.");
  }

  function persistResets(): void {
    saveResetState(reset);
  }

  function requireNonEmptyString(name: string, value: unknown): string {
    if (typeof value !== "string" || value === "") {
      fail(422, "VALIDATION_ERROR", `${name}: String should have at least 1 character`);
    }
    return value;
  }

  /** The link for this token, if it is still valid (rules 5.26, 5.27, 5.32), else null. */
  function validLink(token: string): MockResetLink | null {
    const link = reset.links.find((l) => l.token === token);
    if (!link || link.used || now().getTime() >= link.expiresAt) return null;
    if (reset.links.some((l) => l.userId === link.userId && l.id > link.id)) return null;
    const user = users.find((u) => u.id === link.userId);
    return user && !user.is_admin ? link : null;
  }

  function invalidLink(): never {
    return fail(404, "RESET_LINK_INVALID", "This link is no longer valid. Ask an admin for a new one");
  }

  function authenticate(): MockUser {
    const token = currentToken();
    if (token && token.startsWith(TOKEN_PREFIX)) {
      const id = Number(token.slice(TOKEN_PREFIX.length));
      const user = users.find((u) => u.id === id);
      if (user) return user;
    }
    return fail(401, "NOT_AUTHENTICATED", "Not authenticated.");
  }

  function requireStudent(): MockUser {
    const user = authenticate();
    if (user.is_admin) fail(403, "STUDENT_ONLY", "Admins can't do this.");
    return user;
  }

  function requireAdmin(): MockUser {
    const user = authenticate();
    if (!user.is_admin) fail(403, "ADMIN_ONLY", "Only admins can do this.");
    return user;
  }

  function activeLab(labId: number): Lab {
    const lab = labs.find((l) => l.id === labId);
    return lab ?? fail(404, "LAB_NOT_FOUND", "Lab not found.");
  }

  function isClosed(labId: number, date: string): boolean {
    return closures.some((c) => c.labId === labId && c.date === date);
  }

  function endOf(slot: MockSlot): Date {
    return new Date(slot.start.getTime() + HOUR_MS);
  }

  function slotTime(slot: MockSlot): SlotTime {
    return {
      id: slot.id,
      start_time: toApiTime(slot.start),
      end_time: toApiTime(endOf(slot)),
    };
  }

  function statusOf(b: MockBooking): BookingStatus {
    if (!b.cancelledAt) return "active";
    return b.cancelledBy === "admin" ? "cancelled_by_admin" : "cancelled_by_student";
  }

  /** Slot get-or-create: the same lab and start time always gives the same id. */
  function getOrCreateSlot(labId: number, start: Date): MockSlot {
    const found = slots.find((s) => s.labId === labId && s.start.getTime() === start.getTime());
    if (found) return found;
    const slot: MockSlot = { id: nextSlotId++, labId, start };
    slots.push(slot);
    return slot;
  }

  function activeCount(slotId: number): number {
    return bookings.filter((b) => b.slotId === slotId && !b.cancelledAt).length;
  }

  function slotById(id: number): MockSlot {
    return slots.find((s) => s.id === id)!;
  }

  function labOf(slot: MockSlot): Lab {
    return labs.find((l) => l.id === slot.labId)!;
  }

  function toBooking(b: MockBooking): Booking {
    const slot = slotById(b.slotId);
    const lab = labOf(slot);
    return {
      id: b.id,
      status: statusOf(b),
      lab: { id: lab.id, name: lab.name },
      slot: slotTime(slot),
      created_at: toApiTime(b.createdAt),
      cancelled_at: b.cancelledAt ? toApiTime(b.cancelledAt) : null,
    };
  }

  function toAdminBooking(b: MockBooking): AdminBooking {
    const user = users.find((u) => u.id === b.userId)!;
    return {
      id: b.id,
      status: statusOf(b),
      student_number: user.student_number,
      slot: slotTime(slotById(b.slotId)),
      created_at: toApiTime(b.createdAt),
      cancelled_at: b.cancelledAt ? toApiTime(b.cancelledAt) : null,
    };
  }

  // ---- operations ----

  return {
    async login(studentNumber, password): Promise<LoginResponse> {
      if (
        typeof studentNumber !== "string" ||
        typeof password !== "string" ||
        studentNumber.trim() === "" ||
        studentNumber.length > 32 ||
        password === "" ||
        password.length > 128
      ) {
        fail(422, "VALIDATION_ERROR", "student_number: String should have at least 1 character");
      }
      const user = users.find((u) => u.student_number === studentNumber.trim());
      // Unknown number: the normal 401, nothing counted (rule 5.29).
      if (!user) fail(401, "INVALID_CREDENTIALS", "Student number or password is incorrect.");
      // Locked: refused even with the right password, and the count doesn't change.
      if (isLocked(user)) lockedError(user);
      if (passwordOf(user) !== password) {
        const count = failedCount(user) + 1;
        setFailed(user, count);
        const locking = count >= MAX_FAILED_LOGINS;
        if (locking) lock(user);
        persistResets();
        // The third wrong password locks the account and already gets the locked response.
        if (locking) lockedError(user);
        fail(401, "INVALID_CREDENTIALS", "Student number or password is incorrect.");
      }
      if (failedCount(user) !== 0) {
        setFailed(user, 0);
        persistResets();
      }
      return {
        access_token: `${TOKEN_PREFIX}${user.id}`,
        token_type: "bearer",
        user: { id: user.id, student_number: user.student_number, is_admin: user.is_admin },
      };
    },

    async listLabs(): Promise<Lab[]> {
      authenticate();
      return labs.map((l) => ({ ...l })).sort((a, b) => a.name.localeCompare(b.name));
    },

    async listSlots(labId, date): Promise<SlotDay> {
      authenticate();
      requireInt("lab_id", labId);
      requireDate("date", date);
      const lab = activeLab(labId);
      const current = now();
      if (!inWindow(date, current)) {
        fail(
          422,
          "DATE_OUT_OF_WINDOW",
          "You can only view today and the next 6 days.",
        );
      }
      const closed = isClosed(lab.id, date);
      const day = weekday(date);
      const result: Slot[] = [];
      if (!closed && day !== 0 && day !== 6) {
        for (let i = 0; i < SLOTS_PER_DAY; i++) {
          const slot = getOrCreateSlot(lab.id, joburgHourToUtc(date, FIRST_SLOT_HOUR + i));
          result.push({
            ...slotTime(slot),
            free_seats: Math.max(0, lab.seats - activeCount(slot.id)),
            started: slot.start.getTime() <= current.getTime(),
          });
        }
      }
      return { lab: { ...lab }, date, closed, slots: result };
    },

    async createBooking(slotId): Promise<Booking> {
      const user = requireStudent();
      requireInt("slot_id", slotId);
      const slot = slots.find((s) => s.id === slotId);
      if (!slot) fail(404, "SLOT_NOT_FOUND", "Slot not found.");
      const lab = labOf(slot); // labs are always active in the mock
      const current = now();
      if (slot.start.getTime() <= current.getTime()) {
        fail(409, "SLOT_STARTED", "This slot has already started.");
      }
      const date = dateInJoburg(slot.start);
      if (!inWindow(date, current)) {
        fail(422, "DATE_OUT_OF_WINDOW", "You can only book today and the next 6 days.");
      }
      if (isClosed(lab.id, date)) {
        fail(409, "LAB_CLOSED", "This lab is closed on that date.");
      }
      const mine = bookings.filter((b) => b.userId === user.id && !b.cancelledAt);
      if (mine.some((b) => slotById(b.slotId).start.getTime() === slot.start.getTime())) {
        fail(409, "TIME_CONFLICT", "You already have a booking at that time.");
      }
      if (mine.filter((b) => dateInJoburg(slotById(b.slotId).start) === date).length >= DAILY_LIMIT) {
        fail(409, "DAILY_LIMIT_REACHED", "You can book at most 2 slots a day.");
      }
      if (activeCount(slot.id) >= lab.seats) {
        fail(409, "SLOT_FULL", "This slot is full.");
      }
      const booking: MockBooking = {
        id: nextBookingId++,
        slotId: slot.id,
        userId: user.id,
        createdAt: current,
        cancelledAt: null,
        cancelledBy: null,
      };
      bookings.push(booking);
      return toBooking(booking);
    },

    async cancelBooking(bookingId): Promise<void> {
      const user = requireStudent();
      requireInt("booking_id", bookingId);
      const booking = bookings.find((b) => b.id === bookingId);
      if (!booking) fail(404, "BOOKING_NOT_FOUND", "Booking not found.");
      if (booking.userId !== user.id) {
        fail(403, "NOT_OWNER", "This booking belongs to someone else.");
      }
      if (booking.cancelledAt) {
        fail(409, "BOOKING_ALREADY_CANCELLED", "This booking is already cancelled.");
      }
      const current = now();
      if (slotById(booking.slotId).start.getTime() <= current.getTime()) {
        fail(409, "BOOKING_STARTED", "This booking has already started.");
      }
      booking.cancelledAt = current;
      booking.cancelledBy = "student";
    },

    async listMyBookings(): Promise<Booking[]> {
      const user = requireStudent();
      const current = now().getTime();
      return bookings
        .filter((b) => {
          if (b.userId !== user.id) return false;
          if (statusOf(b) === "cancelled_by_student") return false;
          return endOf(slotById(b.slotId)).getTime() > current;
        })
        .sort(
          (a, b) =>
            slotById(a.slotId).start.getTime() - slotById(b.slotId).start.getTime() || a.id - b.id,
        )
        .map(toBooking);
    },

    async adminListBookings(labId, date): Promise<AdminBookingDay> {
      requireAdmin();
      requireInt("lab_id", labId);
      requireDate("date", date);
      const lab = activeLab(labId);
      const list = bookings
        .filter((b) => {
          const slot = slotById(b.slotId);
          return slot.labId === lab.id && dateInJoburg(slot.start) === date;
        })
        .sort(
          (a, b) =>
            slotById(a.slotId).start.getTime() - slotById(b.slotId).start.getTime() ||
            a.createdAt.getTime() - b.createdAt.getTime() ||
            a.id - b.id,
        )
        .map(toAdminBooking);
      return { lab: { ...lab }, date, closed: isClosed(lab.id, date), bookings: list };
    },

    async closeLab(labId, date): Promise<Closure> {
      requireAdmin();
      requireInt("lab_id", labId);
      const lab = activeLab(labId);
      requireDate("date", date);
      const current = now();
      if (date < todayJoburg(current)) {
        fail(422, "DATE_IN_PAST", "You can't close a lab for a date in the past.");
      }
      if (isClosed(lab.id, date)) {
        fail(409, "ALREADY_CLOSED", "This lab is already closed on that date.");
      }
      const closure: MockClosure = { id: nextClosureId++, labId: lab.id, date };
      closures.push(closure);
      let cancelled = 0;
      for (const b of bookings) {
        const slot = slotById(b.slotId);
        if (!b.cancelledAt && slot.labId === lab.id && dateInJoburg(slot.start) === date) {
          b.cancelledAt = current;
          b.cancelledBy = "admin";
          cancelled++;
        }
      }
      return { id: closure.id, lab_id: lab.id, date, cancelled_bookings: cancelled };
    },

    async requestResetLink(studentNumber): Promise<ResetRequestReceipt> {
      if (
        typeof studentNumber !== "string" ||
        studentNumber.trim() === "" ||
        studentNumber.length > 32
      ) {
        fail(422, "VALIDATION_ERROR", "student_number: String should have at least 1 character");
      }
      const user = users.find((u) => u.student_number === studentNumber.trim());
      // Unknown and not-locked get the same answer, so it doesn't reveal which accounts exist.
      if (!user || !isLocked(user)) {
        fail(409, "ACCOUNT_NOT_LOCKED", "This account isn't locked. Try logging in.");
      }
      if (user.is_admin) lockedError(user); // rule 5.31: no request for a locked admin
      let request = reset.requests.find((r) => r.userId === user.id && r.status === "open");
      if (!request) {
        request = {
          id: reset.nextRequestId++,
          userId: user.id,
          requestedAt: now().getTime(),
          status: "open",
        };
        reset.requests.push(request);
        persistResets();
      }
      return { status: request.status, requested_at: toApiTime(new Date(request.requestedAt)) };
    },

    async checkResetLink(token): Promise<void> {
      requireNonEmptyString("token", token);
      if (!validLink(token)) invalidLink();
    },

    async resetPassword(token, newPassword): Promise<void> {
      requireNonEmptyString("token", token);
      if (typeof newPassword !== "string" || newPassword.length < MIN_PASSWORD_LENGTH) {
        fail(422, "VALIDATION_ERROR", "new_password: String should have at least 8 characters");
      }
      if (newPassword.length > 128) {
        fail(422, "VALIDATION_ERROR", "new_password: String should have at most 128 characters");
      }
      const link = validLink(token) ?? invalidLink();
      reset.passwords[String(link.userId)] = newPassword;
      reset.failed[String(link.userId)] = 0;
      reset.locked = reset.locked.filter((id) => id !== link.userId);
      link.used = true;
      persistResets();
    },

    async adminListResetRequests(): Promise<ResetRequest[]> {
      requireAdmin();
      return reset.requests
        .filter((r) => r.status === "open" && !users.find((u) => u.id === r.userId)!.is_admin)
        .sort((a, b) => a.requestedAt - b.requestedAt || a.id - b.id)
        .map((r) => ({
          id: r.id,
          student_number: users.find((u) => u.id === r.userId)!.student_number,
          status: r.status,
          requested_at: toApiTime(new Date(r.requestedAt)),
        }));
    },

    async createResetLink(requestId): Promise<ResetLink> {
      requireAdmin();
      requireInt("request_id", requestId);
      const request = reset.requests.find((r) => r.id === requestId);
      const student = request ? users.find((u) => u.id === request.userId) : undefined;
      if (!request || !student || student.is_admin) {
        fail(404, "RESET_REQUEST_NOT_FOUND", "Reset request not found.");
      }
      if (request.status === "done") {
        fail(409, "RESET_REQUEST_DONE", "A link was already created for this request.");
      }
      // A newer link replaces every older one: validLink() rejects a link with a newer sibling.
      const created = now().getTime();
      const link: MockResetLink = {
        id: reset.nextLinkId++,
        userId: student.id,
        token: newToken(),
        createdAt: created,
        expiresAt: created + LINK_LIFETIME_MS,
        used: false,
      };
      reset.links.push(link);
      request.status = "done";
      persistResets();
      return {
        student_number: student.student_number,
        token: link.token,
        expires_at: toApiTime(new Date(link.expiresAt)),
      };
    },
  };
}
