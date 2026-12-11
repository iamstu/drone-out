import type { Reason } from "../types/spot";
import styles from "./ReasonList.module.css";

interface ReasonListProps {
  reasons: Reason[];
}

const ICONS: Record<Reason["kind"], string> = {
  good: "✓",
  warn: "⚠",
  bad: "✕",
};

export function ReasonList({ reasons }: ReasonListProps) {
  if (reasons.length === 0) return null;
  return (
    <ul className={styles.list}>
      {reasons.map((r, i) => (
        <li key={i} className={`${styles.item} ${styles[r.kind]}`}>
          <span className={styles.icon} aria-hidden="true">
            {ICONS[r.kind]}
          </span>
          <span>{r.text}</span>
        </li>
      ))}
    </ul>
  );
}
