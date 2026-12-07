import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ApiError } from "../api/client";
import { messageFor } from "../api/errors";
import styles from "./SetPasswordPage.module.css";

const MIN_LENGTH = 8;
const MAX_LENGTH = 128;
const INVALID_LINK = "This link is no longer valid. Ask an admin for a new one";

type LinkState =
  | { kind: "checking" }
  | { kind: "valid" }
  | { kind: "invalid" }
  | { kind: "network"; message: string };

function isInvalidLink(error: unknown): boolean {
  return error instanceof ApiError && error.code === "RESET_LINK_INVALID";
}

/**
 * Set a new password with a reset link (US-12, rule 5.33). Works logged in or not, and never
 * logs anyone in: on success the student goes to /login.
 */
export default function SetPasswordPage() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const [link, setLink] = useState<LinkState>({ kind: "checking" });
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const check = useCallback(() => {
    let current = true;
    setLink({ kind: "checking" });
    api
      .checkResetLink(token)
      .then(() => current && setLink({ kind: "valid" }))
      .catch((e) => {
        if (!current) return;
        setLink(isInvalidLink(e) ? { kind: "invalid" } : { kind: "network", message: messageFor(e) });
      });
    return () => {
      current = false;
    };
  }, [token]);

  useEffect(() => check(), [check]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (password.length < MIN_LENGTH) {
      setFormError(`The password must be at least ${MIN_LENGTH} characters.`);
      return;
    }
    if (password !== again) {
      setFormError("The two passwords don't match.");
      return;
    }
    setBusy(true);
    try {
      await api.resetPassword(token, password);
      navigate("/login", { replace: true, state: { passwordChanged: true } });
    } catch (e) {
      if (isInvalidLink(e)) {
        setLink({ kind: "invalid" });
      } else {
        // A network error keeps the form, so pressing the button again is the retry.
        setFormError(messageFor(e));
      }
      setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.card}>
        <h1>Set a new password</h1>

        {link.kind === "checking" && <p role="status">Checking your link...</p>}

        {link.kind === "invalid" && (
          <p className="error-message" role="alert">
            {INVALID_LINK}
          </p>
        )}

        {link.kind === "network" && (
          <div role="alert">
            <p className="error-message">{link.message}</p>
            <button type="button" onClick={() => check()}>
              Try again
            </button>
          </div>
        )}

        {link.kind === "valid" && (
          <>
            <p>Choose a new password of at least {MIN_LENGTH} characters.</p>
            {formError && (
              <p className="error-message" role="alert">
                {formError}
              </p>
            )}
            <form className={styles.form} onSubmit={onSubmit} noValidate>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="new_password">
                  New password
                </label>
                <input
                  id="new_password"
                  name="new_password"
                  type="password"
                  autoComplete="new-password"
                  maxLength={MAX_LENGTH}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="new_password_again">
                  Type it again
                </label>
                <input
                  id="new_password_again"
                  name="new_password_again"
                  type="password"
                  autoComplete="new-password"
                  maxLength={MAX_LENGTH}
                  value={again}
                  onChange={(e) => setAgain(e.target.value)}
                />
              </div>
              <button type="submit" disabled={busy}>
                {busy ? "Saving..." : "Set new password"}
              </button>
            </form>
          </>
        )}

        <p className={styles.back}>
          <Link to="/login">Back to log in</Link>
        </p>
      </div>
    </div>
  );
}
