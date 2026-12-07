import { useState } from "react";
import type { FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ApiError } from "../api/client";
import { messageFor } from "../api/errors";
import { useAuth } from "../auth/AuthContext";
import { homeFor } from "../auth/session";
import styles from "./LoginPage.module.css";

const ADMIN_LOCKED_MESSAGE = "This account is locked. Ask whoever runs the server to unlock it.";
const REQUEST_SENT_MESSAGE =
  "Your request was sent. An admin will create a reset link and send it to you. Open it to set a new password.";

/** Why the last login was refused, when the account is locked (rules 5.24, 5.31). */
type Locked =
  | { kind: "student"; studentNumber: string; message: string }
  | { kind: "admin" };

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const passwordChanged =
    (location.state as { passwordChanged?: boolean } | null)?.passwordChanged === true;
  const [studentNumber, setStudentNumber] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [locked, setLocked] = useState<Locked | null>(null);
  const [requestBusy, setRequestBusy] = useState(false);
  const [requestSent, setRequestSent] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);

  function clearLocked() {
    setLocked(null);
    setRequestSent(false);
    setRequestError(null);
  }

  async function onRequestLink() {
    if (locked?.kind !== "student") return;
    setRequestBusy(true);
    setRequestError(null);
    try {
      await api.requestResetLink(locked.studentNumber);
      setRequestSent(true);
    } catch (e) {
      setRequestSent(false);
      setRequestError(
        e instanceof ApiError && e.code === "ADMIN_ACCOUNT_LOCKED"
          ? ADMIN_LOCKED_MESSAGE
          : messageFor(e),
      );
    } finally {
      setRequestBusy(false);
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    clearLocked();
    setBusy(true);
    try {
      const user = await login(studentNumber, password);
      navigate(homeFor(user), { replace: true });
    } catch (e) {
      if (e instanceof ApiError && e.code === "ACCOUNT_LOCKED") {
        setLocked({ kind: "student", studentNumber: studentNumber.trim(), message: messageFor(e) });
      } else if (e instanceof ApiError && e.code === "ADMIN_ACCOUNT_LOCKED") {
        setLocked({ kind: "admin" });
      } else {
        setError(messageFor(e));
      }
      setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.card}>
        <h1>Lab booking</h1>
        <p>Log in with your student number and password.</p>
        {passwordChanged && !error && !locked && (
          <p className={styles.success} role="status">
            Your password was changed. Log in with your new password.
          </p>
        )}
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        {locked?.kind === "admin" && (
          <p className="error-message" role="alert">
            {ADMIN_LOCKED_MESSAGE}
          </p>
        )}
        {locked?.kind === "student" && (
          <div className={styles.locked}>
            <p className="error-message" role="alert">
              {locked.message}
            </p>
            <button type="button" disabled={requestBusy} onClick={() => void onRequestLink()}>
              {requestBusy ? "Sending..." : "Request a reset link"}
            </button>
            {requestSent && (
              <p className={styles.success} role="status">
                {REQUEST_SENT_MESSAGE}
              </p>
            )}
            {requestError && (
              <p className="error-message" role="alert">
                {requestError}
              </p>
            )}
          </div>
        )}
        <form className={styles.form} onSubmit={onSubmit}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="student_number">
              Student number
            </label>
            <input
              id="student_number"
              name="student_number"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
              maxLength={32}
              value={studentNumber}
              onChange={(e) => {
                setStudentNumber(e.target.value);
                clearLocked();
              }}
            />
          </div>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="password">
              Password
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button type="submit" disabled={busy}>
            {busy ? "Logging in..." : "Log in"}
          </button>
        </form>
      </div>
    </div>
  );
}
