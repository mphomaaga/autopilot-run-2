import type { Slot } from "../../api";
import { formatTimeRange } from "../../lib/time";
import styles from "./SlotList.module.css";

interface Props {
  slots: Slot[];
  /** The slot being booked right now, if any. */
  bookingSlotId: number | null;
  onBook: (slot: Slot) => void;
}

function seatsText(free: number): string {
  return free === 1 ? "1 seat free" : `${free} seats free`;
}

/** The day's slots: time, free seats, and a Book button on slots that can still be booked. */
export default function SlotList({ slots, bookingSlotId, onBook }: Props) {
  return (
    <ul className={styles.list}>
      {slots.map((slot) => {
        const bookable = !slot.started && slot.free_seats > 0;
        const time = formatTimeRange(slot.start_time, slot.end_time);
        return (
          <li key={slot.id} className={styles.item}>
            <div className={styles.info}>
              <span className={styles.time}>{time}</span>
              <span className={styles.seats}>{seatsText(slot.free_seats)}</span>
            </div>
            {bookable ? (
              <button
                type="button"
                className={styles.book}
                disabled={bookingSlotId !== null}
                aria-label={`Book ${time}`}
                onClick={() => onBook(slot)}
              >
                {bookingSlotId === slot.id ? "Booking..." : "Book"}
              </button>
            ) : (
              <span className={styles.state}>{slot.started ? "Started" : "Full"}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
