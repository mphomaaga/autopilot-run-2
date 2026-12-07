import { useEffect, useState } from "react";
import { api, messageFor } from "../api";
import type { Booking } from "../api";
import BookingList from "../components/student/BookingList";
import styles from "./MyBookingsPage.module.css";

/** The student's upcoming bookings, with a Cancel button on those that haven't started. */
export default function MyBookingsPage() {
  const [bookings, setBookings] = useState<Booking[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listMyBookings()
      .then((list) => {
        if (!cancelled) setBookings(list);
      })
      .catch((e) => {
        if (!cancelled) setLoadError(messageFor(e));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function cancel(booking: Booking) {
    setCancelError(null);
    setCancellingId(booking.id);
    try {
      await api.cancelBooking(booking.id);
      setBookings((list) => (list ? list.filter((b) => b.id !== booking.id) : list));
    } catch (e) {
      setCancelError(messageFor(e));
      // The booking may have started or been cancelled meanwhile: show the current list.
      try {
        setBookings(await api.listMyBookings());
      } catch {
        // Keep the list we have; the error above is already shown.
      }
    } finally {
      setCancellingId(null);
    }
  }

  let content;
  if (loadError) {
    content = (
      <p className="error-message" role="alert">
        {loadError}
      </p>
    );
  } else if (!bookings) {
    content = <p className={styles.message}>Loading...</p>;
  } else if (bookings.length === 0) {
    content = <p className={styles.message}>You have no upcoming bookings.</p>;
  } else {
    content = <BookingList bookings={bookings} cancellingId={cancellingId} onCancel={cancel} />;
  }

  return (
    <div className={styles.page}>
      <h1>My bookings</h1>
      {cancelError && (
        <p className="error-message" role="alert">
          {cancelError}
        </p>
      )}
      {content}
    </div>
  );
}
