import { useState } from "react";
import type { LayerVisibility } from "./LayerToggle";
import styles from "./Legend.module.css";

interface LegendProps {
  layers: LayerVisibility;
}

export function Legend({ layers }: LegendProps) {
  const [open, setOpen] = useState(false);

  return (
    <div className={styles.wrap} aria-label="Map legend">
      {open && (
        <div id="map-legend-popover" className={styles.popover}>
          <div className={styles.group}>
            <span className={styles.groupTitle}>Launch spots</span>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.great}`}>✓</span>
              <span>Great (75–100)</span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.ok}`}>!</span>
              <span>OK (50–74)</span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.club}`}>★</span>
              <span>FAA recreational club field</span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.nofly}`}>✕</span>
              <span>No-fly spot (tap for why)</span>
            </div>
          </div>

          <div className={styles.group}>
            <span className={styles.groupTitle}>Airspace &amp; boundaries</span>
            {layers.faaGrid && (
              <>
                <div className={styles.row}>
                  <span className={`${styles.swatch} ${styles.faaZero}`} />
                  <span>FAA no-fly zone (0 ft ceiling)</span>
                </div>
                <div className={styles.row}>
                  <span className={`${styles.swatch} ${styles.faaGrid}`} />
                  <span>FAA LAANC ceiling grid (100–400 ft)</span>
                </div>
              </>
            )}
            {layers.naturalAreas && (
              <div className={styles.row}>
                <span className={`${styles.swatch} ${styles.natural}`} />
                <span>Natural Area / Open Space (restricted)</span>
              </div>
            )}
            {layers.stadiumRing && (
              <div className={styles.row}>
                <span className={`${styles.lineSwatch} ${styles.stadium}`} />
                <span>Stadium 3 NM event zone</span>
              </div>
            )}
            {layers.obstacles && (
              <div className={styles.row}>
                <span className={`${styles.swatch} ${styles.obstacles}`} />
                <span>Obstacles (bldg heights, power &amp; trees)</span>
              </div>
            )}
          </div>
        </div>
      )}

      <button
        type="button"
        className={styles.trigger}
        aria-expanded={open}
        aria-controls="map-legend-popover"
        onClick={() => setOpen((o) => !o)}
      >
        <span className={styles.miniDots} aria-hidden="true">
          <span className={`${styles.miniDot} ${styles.great}`} />
          <span className={`${styles.miniDot} ${styles.ok}`} />
          <span className={`${styles.miniDot} ${styles.club}`} />
          <span className={`${styles.miniDot} ${styles.faaZeroDot}`} />
        </span>
        <span>Legend {open ? "▾" : "▴"}</span>
      </button>
    </div>
  );
}
