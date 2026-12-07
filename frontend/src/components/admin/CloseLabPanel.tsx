import { useState } from "react";
import { api } from "../../api";
import { messageFor } from "../../api/errors";
import { formatDate, todayJoburg } from "../../lib/time";
import styles from "./CloseLabPanel.module.css";

interface Props {
  labId: number;
  labName: string;
  date: string;
  closed: boolean;
  /** Called after a successful close, with how many bookings were cancelled. */
  onClosed: (cancelled: number) => void;
  /** Called when the API refused, so the screen can reload what the server now says. */
  onRefused: () => void;
}

/** The close-lab button, its confirmation step, and the error shown if the API refuses. */
export default function CloseLabPanel({ labId, labName, date, closed, onClosed, onRefused }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const inPast = date < todayJoburg();
  const disabled = busy || closed || inPast;
  const dateLabel = formatDate(date);

  let hint: string | null = null;
  if (closed) hint = `${labName} is already closed on ${dateLabel}.`;
  else if (inPast) hint = "A lab can't be closed for a date in the past.";

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const closure = await api.closeLab(labId, date);
      setConfirming(false);
      onClosed(closure.cancelled_bookings);
    } catch (e) {
      setConfirming(false);
      setError(messageFor(e));
      onRefused();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={styles.panel} aria-label="Close lab">
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      {confirming && !closed && !inPast ? (
        <div
          className={styles.confirm}
          role="alertdialog"
          aria-labelledby="close-lab-title"
          aria-describedby="close-lab-text"
        >
          <h2 id="close-lab-title" className={styles.title}>
            Close {labName} on {dateLabel}?
          </h2>
          <p id="close-lab-text">
            Every booking for {labName} on {dateLabel} will be cancelled. This can't be undone.
          </p>
          <div className={styles.actions}>
            <button type="button" className={styles.danger} onClick={confirm} disabled={busy}>
              {busy ? "Closing..." : `Yes, close ${labName}`}
            </button>
            <button
              type="button"
              className={styles.secondary}
              onClick={() => setConfirming(false)}
              disabled={busy}
            >
              Keep it open
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          className={styles.danger}
          disabled={disabled}
          onClick={() => {
            setError(null);
            setConfirming(true);
          }}
        >
          Close {labName} on {dateLabel}
        </button>
      )}
      {hint && <p className={styles.hint}>{hint}</p>}
    </section>
  );
}
