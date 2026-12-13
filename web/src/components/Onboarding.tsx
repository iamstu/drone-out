import { useState, type ReactElement } from "react";
import styles from "./Onboarding.module.css";

const STORAGE_KEY = "droneout:onboarding:dismissed:v1";

function isInitiallyDismissed(): boolean {
  if (typeof localStorage === "undefined") return false;
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function Onboarding(): ReactElement | null {
  const [dismissed, setDismissed] = useState<boolean>(isInitiallyDismissed);

  if (dismissed) return null;

  const handleDismiss = (): void => {
    setDismissed(true);
    try {
      localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      // Ignore storage errors
    }
  };

  return (
    <aside className={styles.card} aria-label="Quick start guide">
      <div className={styles.lines}>
        <p>
          <strong>Green &#x2713;</strong> = open launch spots |{" "}
          <strong>Grey &#x2715;</strong> = no-fly (tap to see why)
        </p>
        <p>
          Tap any pin for plain-language reasons, clear circle &amp; 6-hour wind
        </p>
        <p>
          Toggle <strong>Flyable now</strong> to filter by live NOAA gusts
        </p>
      </div>
      <button type="button" className={styles.btn} onClick={handleDismiss}>
        Got it
      </button>
    </aside>
  );
}
