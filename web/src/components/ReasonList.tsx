import type { ReactElement } from "react";
import type { Reason } from "../types/spot";
import styles from "./ReasonList.module.css";

interface ReasonListProps {
  reasons: Reason[];
}

const ICONS: Record<Reason["kind"], string> = {
  good: "\u2713",
  warn: "\u26A0",
  bad: "\u2715",
};

export function ReasonList({ reasons }: ReasonListProps): ReactElement | null {
  if (reasons.length === 0) return null;
  return (
    <ul className={styles.list}>
      {reasons.map((reason) => (
        <li
          key={reason.text}
          className={`${styles.item} ${styles[reason.kind]}`}
        >
          <span className={styles.icon} aria-hidden="true">
            {ICONS[reason.kind]}
          </span>
          <span>{reason.text}</span>
        </li>
      ))}
    </ul>
  );
}
