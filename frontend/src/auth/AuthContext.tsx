import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import { setUnauthenticatedHandler } from "../api/client";
import type { User } from "../api/types";
import { clearSession, loadSession, saveSession } from "./session";
import type { Session } from "./session";

interface AuthValue {
  user: User | null;
  /** Logs in and stores the session, replacing any earlier one. Throws ApiError on failure. */
  login(studentNumber: string, password: string): Promise<User>;
  /**
   * Logs out: clears the stored session and the user at once, without calling the API (the
   * server can't revoke tokens). The route guards then send the user to /login.
   */
  logout(): void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => loadSession());

  // Any 401 NOT_AUTHENTICATED clears the session; the route guards then send the user to /login.
  useEffect(() => {
    setUnauthenticatedHandler(() => {
      clearSession();
      setSession(null);
    });
    return () => setUnauthenticatedHandler(null);
  }, []);

  const login = useCallback(async (studentNumber: string, password: string) => {
    const response = await api.login(studentNumber, password);
    const next: Session = { access_token: response.access_token, user: response.user };
    saveSession(next);
    setSession(next);
    return next.user;
  }, []);

  const logout = useCallback(() => {
    clearSession();
    setSession(null);
  }, []);

  const value = useMemo<AuthValue>(
    () => ({ user: session?.user ?? null, login, logout }),
    [session, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
