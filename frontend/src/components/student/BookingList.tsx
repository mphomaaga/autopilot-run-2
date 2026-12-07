import type { Booking } from "../../api";
import { dateInJoburg, formatDate, formatTimeRange } from "../../lib/time";
import styles from "./BookingList.module.css";

interface Props {
  bookings: Booking[];
  /** The booking being cancelled right now, if any. */
  cancellingId: number | null;
  onCancel: (booking: Booking) => void;
}

/** The student's upcoming bookings. Only active, not-yet-started ones can be cancelled. */
export default function BookingList({ bookings, cancellingId, onCancel }: Props) {
  const now = Date.now();
  return (
    <ul className={styles.list}>
      {bookings.map((booking) => {
        const time = formatTimeRange(booking.slot.start_time, booking.slot.end_time);
        const date = formatDate(dateInJoburg(booking.slot.start_time));
        const started = new Date(booking.slot.start_time).getTime() <= now;
        let action = null;
        if (booking.status === "cancelled_by_admin") {
          action = <span className={styles.note}>Cancelled by admin</span>;
        } else if (booking.status === "active" && !started) {
          action = (
            <button
              type="button"
              className={styles.cancel}
              disabled={cancellingId !== null}
              aria-label={`Cancel ${booking.lab.name} on ${date} at ${time}`}
              onClick={() => onCancel(booking)}
            >
              {cancellingId === booking.id ? "Cancelling..." : "Cancel"}
            </button>
          );
        }
        return (
          <li key={booking.id} className={styles.item}>
            <div className={styles.info}>
              <span className={styles.lab}>{booking.lab.name}</span>
              <span className={styles.when}>
                {date}, {time}
              </span>
            </div>
            {action}
          </li>
        );
      })}
    </ul>
  );
}
