// Everything shown to users is in Africa/Johannesburg, whatever the device's time zone
// (rule 5.20). Johannesburg is UTC+2 all year (no daylight saving).

export const TZ = "Africa/Johannesburg";
const OFFSET_HOURS = 2;
const WINDOW_DAYS = 7;

const dateKeyFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
const timeFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: TZ,
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const dayFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: TZ,
  weekday: "short",
  day: "numeric",
  month: "short",
});

const DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

function toDate(value: string | Date): Date {
  return typeof value === "string" ? new Date(value) : value;
}

/** True for a real calendar date written YYYY-MM-DD. */
export function isDateString(value: string): boolean {
  const m = DATE_RE.exec(value);
  if (!m) return false;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const t = new Date(Date.UTC(y, mo - 1, d));
  return t.getUTCFullYear() === y && t.getUTCMonth() === mo - 1 && t.getUTCDate() === d;
}

function parts(date: string): [number, number, number] {
  const m = DATE_RE.exec(date);
  if (!m) throw new Error(`Not a YYYY-MM-DD date: ${date}`);
  return [Number(m[1]), Number(m[2]), Number(m[3])];
}

/** The Johannesburg calendar date (YYYY-MM-DD) of an instant. */
export function dateInJoburg(instant: string | Date): string {
  return dateKeyFormat.format(toDate(instant));
}

/** Today's date in Johannesburg, whatever the device's time zone. */
export function todayJoburg(now: Date = new Date()): string {
  return dateInJoburg(now);
}

/** `date` plus `days` calendar days (negative allowed). */
export function addDays(date: string, days: number): string {
  const [y, m, d] = parts(date);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

/** The 7 bookable dates: today and the next 6 days, in Johannesburg (rule 5.8). */
export function windowDates(now: Date = new Date()): string[] {
  const today = todayJoburg(now);
  return Array.from({ length: WINDOW_DAYS }, (_, i) => addDays(today, i));
}

export function inWindow(date: string, now: Date = new Date()): boolean {
  return windowDates(now).includes(date);
}

/** 0 = Sunday ... 6 = Saturday, for a Johannesburg calendar date. */
export function weekday(date: string): number {
  const [y, m, d] = parts(date);
  return new Date(Date.UTC(y, m - 1, d)).getUTCDay();
}

/** The UTC instant at `hour`:00 Johannesburg time on `date`. */
export function joburgHourToUtc(date: string, hour: number): Date {
  const [y, m, d] = parts(date);
  return new Date(Date.UTC(y, m - 1, d, hour - OFFSET_HOURS));
}

/** An instant as the API writes it: YYYY-MM-DDTHH:MM:SSZ. */
export function toApiTime(instant: Date): string {
  return instant.toISOString().replace(/\.\d{3}Z$/, "Z");
}

/** "08:00" (24-hour, Johannesburg). */
export function formatTime(instant: string | Date): string {
  return timeFormat.format(toDate(instant));
}

/** "08:00-09:00". */
export function formatTimeRange(start: string | Date, end: string | Date): string {
  return `${formatTime(start)}-${formatTime(end)}`;
}

/** "Mon, 7 Jan" for a YYYY-MM-DD date. */
export function formatDate(date: string): string {
  const [y, m, d] = parts(date);
  // Noon UTC is the same calendar day in Johannesburg.
  return dayFormat.format(new Date(Date.UTC(y, m - 1, d, 12)));
}

/** "Mon, 7 Jan, 08:00" for an instant. */
export function formatDateTime(instant: string | Date): string {
  return `${dayFormat.format(toDate(instant))}, ${formatTime(instant)}`;
}
