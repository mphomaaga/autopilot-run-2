// An in-memory ApiClient that follows docs/api.yaml, including the booking, cancelling and
// closing rules and their error codes. It uses the browser clock for "now". State lives
// until the page is reloaded.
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
  Slot,
  SlotDay,
  SlotTime,
  User,
} from "./types";

const HOUR_MS = 60 * 60 * 1000;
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

  // ---- helpers ----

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
      if (!user || user.password !== password) {
        fail(401, "INVALID_CREDENTIALS", "Student number or password is incorrect.");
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
  };
}
