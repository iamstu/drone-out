import { useEffect } from "react";
import type { DataMeta } from "../hooks/useSpots";
import { DRONE_CLASS_META } from "../lib/flyability";
import styles from "./AboutPanel.module.css";

interface AboutPanelProps {
  meta: DataMeta | null;
  onClose: () => void;
}

const WEIGHT_LABELS: Record<string, string> = {
  open: "Open clear radius",
  trees: "Tree clearance (<50 m)",
  power: "Power line & tower clearance",
  buildings: "Nearby building height (<100 m)",
  people: "Distance from homes, schools & hospitals",
  airspace: "FAA airspace ceiling",
  slope: "Launch ground flatness (slope)",
  surface: "Ground surface (grass vs paved/sand)",
};

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "unknown";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function AboutPanel({ meta, onClose }: AboutPanelProps) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className={styles.backdrop}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={styles.modal}
        role="dialog"
        aria-modal="true"
        aria-labelledby="about-dialog-title"
      >
        <div className={styles.header}>
          <h2 id="about-dialog-title" className={styles.title}>
            About Drone Out
          </h2>
          <button
            type="button"
            className={styles.closeBtn}
            onClick={onClose}
            aria-label="Close about dialog"
          >
            ✕
          </button>
        </div>

        <div className={styles.body}>
          <p className={styles.lead}>
            <strong>Drone Out</strong> helps recreational drone pilots in Fort
            Collins find open, flat launch spots clear of obstacles and known
            restrictions — and explains <em>why</em> each spot scored the way it
            did.
          </p>

          <section className={styles.section}>
            <h3>How scoring works (0–100)</h3>
            <p className={styles.note}>
              For each park or open space in Overture Maps, buffered obstacles
              (buildings, trees, power lines, roads, water, and sensitive areas)
              are subtracted to find the largest clear launch circle. Spots are
              scored using transparent, openly stated weights:
            </p>
            {meta && (
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Factor</th>
                    <th className={styles.num}>Weight</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(meta.scoreWeights).map(([k, w]) => (
                    <tr key={k}>
                      <td>{WEIGHT_LABELS[k] ?? k}</td>
                      <td className={styles.num}>{w}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className={styles.note}>
              <strong>Hard no-fly disqualifiers</strong> (shown greyed out with
              their reason): 0 ft FAA ceilings, federal no-drone zones, Fort
              Collins Natural Areas (Muni Code §23-193), Colorado State Parks,
              cemeteries, memorials, monuments, museums, religious centers,
              government/emergency/utility facilities, or launch slope &gt; 10°.
            </p>
          </section>

          <section className={styles.section}>
            <h3>Live wind thresholds</h3>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Drone class</th>
                  <th>Good</th>
                  <th>Marginal</th>
                  <th>No-fly</th>
                </tr>
              </thead>
              <tbody>
                {(["mini", "standard"] as const).map((cls) => {
                  const m = DRONE_CLASS_META[cls];
                  return (
                    <tr key={cls}>
                      <td>
                        {m.label} ({m.subtitle})
                      </td>
                      <td>&lt;{m.goodMax} mph</td>
                      <td>
                        {m.goodMax}–{m.marginalMax} mph
                      </td>
                      <td>&gt;{m.marginalMax} mph</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <section className={styles.section}>
            <h3>Data sources &amp; freshness</h3>
            <ul className={styles.list}>
              <li>
                <strong>Overture Maps Foundation</strong> (release{" "}
                <code>{meta?.overtureRelease ?? "2026-11-18.0"}</code>): parks,
                land use, buildings &amp; heights, trees, power lines, roads,
                water, sensitive POIs, and vector basemap tiles.
              </li>
              <li>
                <strong>FAA UAS Data Delivery System</strong> (fetched{" "}
                {formatDate(meta?.faaFetchedAtUtc)}): LAANC altitude grids,
                Canvas Stadium event zone, recreational club fields.
              </li>
              <li>
                <strong>USGS 3DEP</strong> ({meta?.demSource ?? "10 m DEM"}):
                elevation and launch slope.
              </li>
              <li>
                <strong>NOAA / National Weather Service</strong> (live from{" "}
                <code>api.weather.gov</code>): hourly wind speed, gusts,
                direction, temperature, and precipitation chance.
              </li>
            </ul>
          </section>

          <section className={styles.disclaimer}>
            <h3>Disclaimer &amp; attribution</h3>
            <p>
              Drone Out reports estimated launch suitability and known
              restrictions — <strong>never legal flight permission</strong>.
              Missing map data does not mean an area is obstacle-free or
              permitted. Always verify local park rules, active TFRs, and
              airspace in{" "}
              <a
                href="https://www.faa.gov/uas/getting_started/b4ufly"
                target="_blank"
                rel="noopener noreferrer"
              >
                FAA B4UFLY ↗
              </a>{" "}
              before takeoff.
            </p>
            <p className={styles.attrib}>
              © OpenStreetMap contributors (ODbL) · Overture Maps Foundation ·
              FAA · USGS 3DEP · NOAA/NWS
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
