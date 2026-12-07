import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { messageFor } from "../api/errors";
import type { AdminBookingDay, Lab } from "../api/types";
import BookingsTable from "../components/admin/BookingsTable";
import CloseLabPanel from "../components/admin/CloseLabPanel";
import { formatDate, isDateString, todayJoburg } from "../lib/time";
import styles from "./AdminBookingsPage.module.css";

/** Admin screen: pick a lab and a date, see every booking, close the lab for that date. */
export default function AdminBookingsPage() {
  const [labs, setLabs] = useState<Lab[] | null>(null);
  const [labsError, setLabsError] = useState<string | null>(null);
  const [labId, setLabId] = useState<number | null>(null);
  const [date, setDate] = useState(() => todayJoburg());

  const [day, setDay] = useState<AdminBookingDay | null>(null);
  const [loading, setLoading] = useState(false);
  const [dayError, setDayError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const requestId = useRef(0);

  const loadLabs = useCallback(() => {
    setLabsError(null);
    setLabs(null);
    api
      .listLabs()
      .then((list) => {
        setLabs(list);
        setLabId((current) => current ?? list[0]?.id ?? null);
      })
      .catch((e) => setLabsError(messageFor(e)));
  }, []);

  useEffect(() => {
    loadLabs();
  }, [loadLabs]);

  const loadDay = useCallback(async () => {
    if (labId === null || !isDateString(date)) {
      requestId.current++;
      setDay(null);
      setLoading(false);
      return;
    }
    const id = ++requestId.current;
    setLoading(true);
    setDayError(null);
    try {
      const result = await api.adminListBookings(labId, date);
      if (id === requestId.current) setDay(result);
    } catch (e) {
      if (id === requestId.current) {
        setDay(null);
        setDayError(messageFor(e));
      }
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [labId, date]);

  useEffect(() => {
    void loadDay();
  }, [loadDay]);

  const lab = labs?.find((l) => l.id === labId) ?? null;
  const validDate = isDateString(date);

  return (
    <div className={styles.page}>
      <h1>Bookings</h1>

      {labsError && (
        <div role="alert">
          <p className="error-message">{labsError}</p>
          <button type="button" onClick={loadLabs}>
            Try again
          </button>
        </div>
      )}
      {!labs && !labsError && <p role="status">Loading labs...</p>}
      {labs && labs.length === 0 && <p>There are no labs to show.</p>}

      {labs && labs.length > 0 && (
        <>
          <div className={styles.controls}>
            <div className={styles.field}>
              <label htmlFor="lab">Lab</label>
              <select
                id="lab"
                value={labId ?? ""}
                onChange={(e) => {
                  setNotice(null);
                  requestId.current++; // ignore any answer still on its way for the old choice
                  setDay(null);
                  setDayError(null);
                  setLabId(Number(e.target.value));
                }}
              >
                {labs.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>
            <div className={styles.field}>
              <label htmlFor="date">Date</label>
              <input
                id="date"
                type="date"
                value={date}
                onChange={(e) => {
                  setNotice(null);
                  requestId.current++; // ignore any answer still on its way for the old choice
                  setDay(null);
                  setDayError(null);
                  setDate(e.target.value);
                }}
              />
            </div>
          </div>

          {!validDate && <p className={styles.muted}>Pick a date to see its bookings.</p>}

          {validDate && lab && (
            <>
              <h2 className={styles.heading}>
                {lab.name}, {formatDate(date)}
                {day?.closed && <span className={styles.closedBadge}>Closed</span>}
              </h2>

              {notice && (
                <p className={styles.notice} role="status">
                  {notice}
                </p>
              )}

              <CloseLabPanel
                labId={lab.id}
                labName={lab.name}
                date={date}
                closed={day?.closed ?? false}
                onClosed={(cancelled) => {
                  setNotice(
                    cancelled === 1
                      ? `${lab.name} is closed on ${formatDate(date)}. 1 booking was cancelled.`
                      : `${lab.name} is closed on ${formatDate(date)}. ${cancelled} bookings were cancelled.`,
                  );
                  void loadDay();
                }}
                onRefused={() => {
                  setNotice(null);
                  void loadDay();
                }}
              />

              {loading && <p role="status">Loading bookings...</p>}
              {dayError && (
                <div role="alert">
                  <p className="error-message">{dayError}</p>
                  <button type="button" onClick={() => void loadDay()}>
                    Try again
                  </button>
                </div>
              )}
              {!loading && !dayError && day && day.bookings.length === 0 && (
                <p className={styles.muted}>
                  No bookings for {lab.name} on {formatDate(date)}.
                </p>
              )}
              {day && day.bookings.length > 0 && <BookingsTable bookings={day.bookings} />}
            </>
          )}
        </>
      )}
    </div>
  );
}
