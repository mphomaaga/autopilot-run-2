import { formatDate } from "../../lib/time";
import styles from "./Picker.module.css";

interface Props {
  dates: string[];
  value: string;
  onChange: (date: string) => void;
}

/** One button per bookable date (today and the next 6 days). */
export default function DatePicker({ dates, value, onChange }: Props) {
  return (
    <fieldset className={styles.group}>
      <legend className={styles.label}>Date</legend>
      <div className={styles.dates}>
        {dates.map((date) => (
          <button
            key={date}
            type="button"
            className={styles.date}
            aria-pressed={date === value}
            onClick={() => onChange(date)}
          >
            {formatDate(date)}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
