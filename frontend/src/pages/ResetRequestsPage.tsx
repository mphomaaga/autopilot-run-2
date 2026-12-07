import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ApiError } from "../api/client";
import { messageFor } from "../api/errors";
import type { ResetLink, ResetRequest } from "../api/types";
import ResetLinkBox from "../components/admin/ResetLinkBox";
import { formatDateTime } from "../lib/time";
import styles from "./ResetRequestsPage.module.css";

/** Admin screen: open reset requests from locked students, and a "Create link" for each. */
export default function ResetRequestsPage() {
  const [requests, setRequests] = useState<ResetRequest[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [creatingId, setCreatingId] = useState<number | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  // Links made on this visit, newest first. Component state only: leaving the page loses them.
  const [links, setLinks] = useState<ResetLink[]>([]);
  const loadId = useRef(0);

  const load = useCallback(async () => {
    const id = ++loadId.current;
    setLoadError(null);
    try {
      const list = await api.adminListResetRequests();
      if (id === loadId.current) setRequests(list);
    } catch (e) {
      if (id === loadId.current) setLoadError(messageFor(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onCreate(request: ResetRequest) {
    setCreatingId(request.id);
    setCreateError(null);
    try {
      const link = await api.createResetLink(request.id);
      setLinks((current) => [link, ...current]);
      loadId.current++; // ignore a list answer still on its way: it may still hold this request
      setRequests((current) => current?.filter((r) => r.id !== request.id) ?? null);
    } catch (e) {
      if (e instanceof ApiError && e.code === "RESET_REQUEST_DONE") {
        setCreateError(
          `A link for ${request.student_number} was already created, probably by another admin. The list has been reloaded.`,
        );
        void load();
      } else if (e instanceof ApiError && e.code === "RESET_REQUEST_NOT_FOUND") {
        setCreateError(`${messageFor(e)} The list has been reloaded.`);
        void load();
      } else {
        setCreateError(messageFor(e));
      }
    } finally {
      setCreatingId(null);
    }
  }

  return (
    <div className={styles.page}>
      <h1>Reset requests</h1>

      {links.map((link) => (
        <ResetLinkBox key={link.token} link={link} />
      ))}

      {createError && (
        <p className="error-message" role="alert">
          {createError}
        </p>
      )}

      {loadError && (
        <div role="alert">
          <p className="error-message">{loadError}</p>
          <button type="button" onClick={() => void load()}>
            Try again
          </button>
        </div>
      )}
      {!requests && !loadError && <p role="status">Loading requests...</p>}
      {requests && requests.length === 0 && (
        <p className={styles.muted}>There are no open reset requests.</p>
      )}
      {requests && requests.length > 0 && (
        <ul className={styles.list}>
          {requests.map((r) => (
            <li key={r.id} className={styles.item}>
              <div className={styles.info}>
                <span className={styles.student}>{r.student_number}</span>
                <span className={styles.time}>Asked {formatDateTime(r.requested_at)}</span>
              </div>
              <button
                type="button"
                disabled={creatingId !== null}
                aria-label={`Create link for ${r.student_number}`}
                onClick={() => void onCreate(r)}
              >
                {creatingId === r.id ? "Creating..." : "Create link"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
