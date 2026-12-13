import { useState, type ReactElement } from "react";
import styles from "./LayerToggle.module.css";

/** Toggleable map overlays controlled by LayerToggle and reflected in MapView & Legend. */
export interface LayerVisibility {
  faaGrid: boolean; // FAA UAS Facility Map LAANC ceilings & 0 ft no-fly zones
  naturalAreas: boolean; // Overture protected Natural Area / Open Space polygons
  stadiumRing: boolean; // Canvas Stadium 3 NM event TFR boundary
  obstacles: boolean; // Overture PMTiles building heights, power lines, and trees
}

interface LayerToggleProps {
  layers: LayerVisibility;
  onChange: (next: LayerVisibility) => void;
}

const ITEMS: { key: keyof LayerVisibility; label: string; hint: string }[] = [
  { key: "faaGrid", label: "FAA airspace grid", hint: "LAANC ceilings" },
  {
    key: "naturalAreas",
    label: "Natural Areas",
    hint: "Protected boundaries",
  },
  {
    key: "stadiumRing",
    label: "Stadium 3 NM ring",
    hint: "Event TFR boundary",
  },
  {
    key: "obstacles",
    label: "Obstacles",
    hint: "Building heights, power & trees",
  },
];

export function LayerToggle({
  layers,
  onChange,
}: LayerToggleProps): ReactElement {
  const [open, setOpen] = useState(false);

  return (
    <div className={styles.wrap}>
      <button
        type="button"
        className={styles.trigger}
        aria-expanded={open}
        aria-controls="map-layers-popover"
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        Layers {open ? "\u25B4" : "\u25BE"}
      </button>

      {open && (
        <div
          id="map-layers-popover"
          className={styles.panel}
          role="group"
          aria-label="Map overlay layers"
        >
          {ITEMS.map((item) => (
            <label key={item.key} className={styles.row}>
              <input
                type="checkbox"
                checked={layers[item.key]}
                onChange={(event) =>
                  onChange({ ...layers, [item.key]: event.target.checked })
                }
              />
              <span className={styles.text}>
                <span className={styles.label}>{item.label}</span>
                <span className={styles.hint}>{item.hint}</span>
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
