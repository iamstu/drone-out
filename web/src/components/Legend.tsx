import { useState, type ReactElement } from "react";
import { DEFAULT_TIER_CUTOFFS } from "../lib/constants";
import type { LayerVisibility } from "./LayerToggle";
import styles from "./Legend.module.css";

interface LegendProps {
  layers: LayerVisibility;
  tierCutoffs?: { great: number; ok: number };
}

interface OverlayLegendRow {
  layer: keyof LayerVisibility;
  swatchClass: string;
  label: string;
}

const OVERLAY_LEGEND_ROWS: readonly OverlayLegendRow[] = [
  {
    layer: "faaGrid",
    swatchClass: `${styles.swatch} ${styles.faaZero}`,
    label: "FAA no-fly zone (0 ft ceiling)",
  },
  {
    layer: "faaGrid",
    swatchClass: `${styles.swatch} ${styles.faaGrid}`,
    label: "FAA LAANC ceiling grid (100-400 ft)",
  },
  {
    layer: "naturalAreas",
    swatchClass: `${styles.swatch} ${styles.natural}`,
    label: "Natural Area / Open Space (restricted)",
  },
  {
    layer: "stadiumRing",
    swatchClass: `${styles.lineSwatch} ${styles.stadium}`,
    label: "Stadium 3 NM event zone",
  },
  {
    layer: "obstacles",
    swatchClass: `${styles.swatch} ${styles.obstacles}`,
    label: "Obstacles (bldg heights, power & trees)",
  },
];

export function Legend({ layers, tierCutoffs }: LegendProps): ReactElement {
  const [open, setOpen] = useState(false);
  const greatMin = tierCutoffs?.great ?? DEFAULT_TIER_CUTOFFS.great;
  const okMin = tierCutoffs?.ok ?? DEFAULT_TIER_CUTOFFS.ok;
  const activeOverlays = OVERLAY_LEGEND_ROWS.filter((row) => layers[row.layer]);

  return (
    <div className={styles.wrap} aria-label="Map legend">
      {open && (
        <div id="map-legend-popover" className={styles.popover}>
          <div className={styles.group}>
            <span className={styles.groupTitle}>Launch spots</span>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.great}`}>&#x2713;</span>
              <span>Great ({greatMin}-100)</span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.ok}`}>!</span>
              <span>
                OK ({okMin}-{greatMin - 1})
              </span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.club}`}>&#x2605;</span>
              <span>FAA recreational club field</span>
            </div>
            <div className={styles.row}>
              <span className={`${styles.dot} ${styles.nofly}`}>&#x2715;</span>
              <span>No-fly spot (tap for why)</span>
            </div>
          </div>

          {activeOverlays.length > 0 && (
            <div className={styles.group}>
              <span className={styles.groupTitle}>
                Airspace &amp; boundaries
              </span>
              {activeOverlays.map((row) => (
                <div key={row.label} className={styles.row}>
                  <span className={row.swatchClass} />
                  <span>{row.label}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <button
        type="button"
        className={styles.trigger}
        aria-expanded={open}
        aria-controls="map-legend-popover"
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        <span className={styles.miniDots} aria-hidden="true">
          <span className={`${styles.miniDot} ${styles.great}`} />
          <span className={`${styles.miniDot} ${styles.ok}`} />
          <span className={`${styles.miniDot} ${styles.club}`} />
          <span className={`${styles.miniDot} ${styles.faaZeroDot}`} />
        </span>
        <span>Legend {open ? "\u25BE" : "\u25B4"}</span>
      </button>
    </div>
  );
}
