import { DRONE_CLASS_META, type DroneClass } from "../lib/flyability";
import styles from "./DroneClassToggle.module.css";

interface DroneClassToggleProps {
  value: DroneClass;
  onChange: (value: DroneClass) => void;
}

const CLASSES: DroneClass[] = ["mini", "standard"];

export function DroneClassToggle({ value, onChange }: DroneClassToggleProps) {
  return (
    <div
      className={styles.group}
      role="group"
      aria-label="Drone weight class for wind limits"
    >
      {CLASSES.map((cls) => {
        const meta = DRONE_CLASS_META[cls];
        const active = value === cls;
        return (
          <button
            key={cls}
            type="button"
            className={`${styles.btn} ${active ? styles.active : ""}`}
            aria-pressed={active}
            onClick={() => onChange(cls)}
            title={`${meta.label} (${meta.subtitle}) — gusts <${meta.goodMax} mph good, >${meta.marginalMax} mph no-fly`}
          >
            <span>{meta.label}</span>
            <span className={styles.sub}>{meta.subtitle}</span>
          </button>
        );
      })}
    </div>
  );
}
