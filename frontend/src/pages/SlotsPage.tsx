import { useCallback, useEffect, useRef, useState } from "react";
import { api, messageFor } from "../api";
import type { Lab, Slot, SlotDay } from "../api";
import DatePicker from "../components/student/DatePicker";
import LabPicker from "../components/student/LabPicker";
import SlotList from "../components/student/SlotList";
import { formatDate, formatTimeRange, weekday, windowDates } from "../lib/time";
import styles from "./SlotsPage.module.css";

/** Lab and slot picker: choose a lab and one of the next 7 days, then book a slot. */
export default function SlotsPage() {
  const [dates] = useState(() => windowDates());
  const [labs, setLabs] = useState<Lab[] | null>(null);
  const [labId, setLabId] = useState<number | null>(null);
  const [date, setDate] = useState(dates[0]);
  const [day, setDay] = useState<SlotDay | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [bookError, setBookError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const [bookingSlotId, setBookingSlotId] = useState<number | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    let cancelled = false;
    api
      .listLabs()
      .then((list) => {
        if (cancelled) return;
        setLabs(list);
        if (list.length > 0) setLabId(list[0].id);
        else setLoading(false);
      })
      .catch((e) => {
        if (cancelled) return;
        setLoadError(messageFor(e));
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  /** Loads a lab's slots for a date. `quiet` keeps the current list on screen while it loads. */
  const loadSlots = useCallback(async (lab: number, d: string, quiet: boolean) => {
    const ticket = ++latest.current;
    if (!quiet) {
      setLoading(true);
      setDay(null);
    }
    try {
      const result = await api.listSlots(lab, d);
      if (ticket !== latest.current) return;
      setDay(result);
      setLoadError(null);
    } catch (e) {
      if (ticket !== latest.current) return;
      setLoadError(messageFor(e));
    } finally {
      if (ticket === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (labId !== null) void loadSlots(labId, date, false);
  }, [labId, date, loadSlots]);

  function chooseLab(id: number) {
    setBookError(null);
    setConfirmation(null);
    setLabId(id);
  }

  function chooseDate(d: string) {
    setBookError(null);
    setConfirmation(null);
    setDate(d);
  }

  async function book(slot: Slot) {
    if (labId === null) return;
    setBookError(null);
    setConfirmation(null);
    setBookingSlotId(slot.id);
    try {
      const booking = await api.createBooking(slot.id);
      setConfirmation(
        `Booked ${booking.lab.name} on ${formatDate(date)}, ${formatTimeRange(
          booking.slot.start_time,
          booking.slot.end_time,
        )}.`,
      );
    } catch (e) {
      setBookError(messageFor(e));
    } finally {
      setBookingSlotId(null);
    }
    // Success or refusal, show the current seat counts.
    await loadSlots(labId, date, true);
  }

  let content;
  if (loading) {
    content = <p className={styles.message}>Loading...</p>;
  } else if (loadError && !day) {
    content = (
      <p className="error-message" role="alert">
        {loadError}
      </p>
    );
  } else if (labs && labs.length === 0) {
    content = <p className={styles.message}>No labs are available.</p>;
  } else if (day?.closed) {
    content = <p className={styles.message}>This lab is closed on this date.</p>;
  } else if (day && day.slots.length === 0) {
    const weekend = weekday(date) === 0 || weekday(date) === 6;
    content = (
      <p className={styles.message}>
        {weekend ? "Labs are open Monday to Friday." : "There are no slots on this date."}
      </p>
    );
  } else if (day) {
    content = <SlotList slots={day.slots} bookingSlotId={bookingSlotId} onBook={book} />;
  }

  // Results of a booking attempt sit at the bottom of the screen, so they are visible
  // wherever the student has scrolled to.
  const hasNotices = Boolean(confirmation || bookError || (loadError && day));

  return (
    <div className={hasNotices ? `${styles.page} ${styles.pageWithNotices}` : styles.page}>
      <h1>Book a slot</h1>
      {labs && labs.length > 0 && <LabPicker labs={labs} labId={labId} onChange={chooseLab} />}
      <DatePicker dates={dates} value={date} onChange={chooseDate} />
      {content}
      {hasNotices && (
        <div className={styles.notices}>
          {confirmation && (
            <p className={`${styles.notice} ${styles.status}`} role="status">
              {confirmation}
            </p>
          )}
          {bookError && (
            <p className={`${styles.notice} error-message`} role="alert">
              {bookError}
            </p>
          )}
          {loadError && day && (
            <p className={`${styles.notice} error-message`} role="alert">
              {loadError}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
