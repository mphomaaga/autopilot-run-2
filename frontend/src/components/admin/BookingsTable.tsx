import type { AdminBooking, BookingStatus } from "../../api/types";
import { formatTimeRange } from "../../lib/time";
import styles from "./BookingsTable.module.css";

const STATUS_LABEL: Record<BookingStatus, string> = {
  active: "Active",
  cancelled_by_student: "Cancelled by student",
  cancelled_by_admin: "Cancelled by admin",
};

/** Every booking for the chosen lab and date: time, student number and status (US-6). */
export default function BookingsTable({ bookings }: { bookings: AdminBooking[] }) {
  return (
    <table className={styles.table}>
      <caption className={styles.caption}>Bookings (times are Africa/Johannesburg, 24-hour)</caption>
      <thead>
        <tr>
          <th scope="col">Time</th>
          <th scope="col">Student</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {bookings.map((b) => {
          const cancelled = b.status !== "active";
          return (
            <tr key={b.id} className={cancelled ? styles.cancelled : undefined}>
              <td>{formatTimeRange(b.slot.start_time, b.slot.end_time)}</td>
              <td className={styles.student}>{b.student_number}</td>
              <td>
                <span className={cancelled ? styles.badgeCancelled : styles.badgeActive}>
                  {STATUS_LABEL[b.status]}
                </span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
