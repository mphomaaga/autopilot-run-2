import type { Lab } from "../../api";
import styles from "./Picker.module.css";

interface Props {
  labs: Lab[];
  labId: number | null;
  onChange: (labId: number) => void;
}

/** A drop-down of the active labs. */
export default function LabPicker({ labs, labId, onChange }: Props) {
  return (
    <div className={styles.group}>
      <label className={styles.label} htmlFor="lab-select">
        Lab
      </label>
      <select
        id="lab-select"
        className={styles.select}
        value={labId ?? ""}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {labs.map((lab) => (
          <option key={lab.id} value={lab.id}>
            {lab.name} ({lab.seats} seats)
          </option>
        ))}
      </select>
    </div>
  );
}
