import type { ReactElement } from "react";
import { DRONE_CLASS_META, type DroneClass } from "../lib/flyability";
import styles from "./DroneClassToggle.module.css";

interface DroneClassToggleProps {
  value: DroneClass;
  onChange: (value: DroneClass) => void;
}

const CLASSES: DroneClass[] = ["mini", "standard"];

export function DroneClassToggle({
  value,
  onChange,
}: DroneClassToggleProps): ReactElement {
  return (
    <div
      className={styles.group}
      role="group"
      aria-label="Drone weight class for wind limits"
    >
      {CLASSES.map((droneClass) => {
        const classMeta = DRONE_CLASS_META[droneClass];
        const isActive = value === droneClass;
        return (
          <button
            key={droneClass}
            type="button"
            className={`${styles.btn} ${isActive ? styles.active : ""}`}
            aria-pressed={isActive}
            onClick={() => onChange(droneClass)}
            title={`${classMeta.label} (${classMeta.subtitle}) - gusts <${classMeta.goodMax} mph good, >${classMeta.marginalMax} mph no-fly`}
          >
            <span>{classMeta.label}</span>
            <span className={styles.sub}>{classMeta.subtitle}</span>
          </button>
        );
      })}
    </div>
  );
}
