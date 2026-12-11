import styles from "./Legend.module.css";

export function Legend() {
  return (
    <div className={styles.legend} aria-label="Map legend">
      <span className={styles.item}>
        <span className={`${styles.dot} ${styles.great}`}>✓</span> Great
      </span>
      <span className={styles.item}>
        <span className={`${styles.dot} ${styles.ok}`}>!</span> OK
      </span>
      <span className={styles.item}>
        <span className={`${styles.dot} ${styles.club}`}>★</span> Club
      </span>
      <span className={styles.item}>
        <span className={`${styles.dot} ${styles.nofly}`}>✕</span> No-fly (tap
        for why)
      </span>
    </div>
  );
}
