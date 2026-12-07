import type { User } from "../api/types";

/** The login response's token and user, kept in sessionStorage (closing the tab ends it). */
export interface Session {
  access_token: string;
  user: User;
}

export const STORAGE_KEY = "lab-booking.auth";

export function loadSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw) as Partial<Session> | null;
    const user = data?.user;
    if (
      typeof data?.access_token === "string" &&
      user &&
      typeof user.id === "number" &&
      typeof user.student_number === "string" &&
      typeof user.is_admin === "boolean"
    ) {
      return { access_token: data.access_token, user };
    }
  } catch {
    // unreadable storage or bad JSON means no session
  }
  return null;
}

export function saveSession(session: Session): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // storage unavailable: the session lasts until reload
  }
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // nothing to clear
  }
}

/** The bearer token for API calls, or null when logged out. */
export function getToken(): string | null {
  return loadSession()?.access_token ?? null;
}

/** Where a user lands: students on /slots, admins on /admin. */
export function homeFor(user: User): string {
  return user.is_admin ? "/admin" : "/slots";
}
