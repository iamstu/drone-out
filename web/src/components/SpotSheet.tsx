import { useState } from "react";
import { formatDistanceM } from "../lib/distance";
import type { DroneClass } from "../lib/flyability";
import { TIER_META, spotBadgeSymbol, spotMarkerColor } from "../lib/tiers";
import type { GridForecast } from "../lib/wind";
import type { SpotFeature } from "../types/spot";
import { ReasonList } from "./ReasonList";
import { WindStrip } from "./WindStrip";
import styles from "./SpotSheet.module.css";

interface SpotSheetProps {
  spot: SpotFeature;
  onClose: () => void;
  droneClass: DroneClass;
  forecast: GridForecast | undefined;
  windLoading: boolean;
  windError: string | undefined;
  onRetryWind: () => void;
  distanceM: number | null;
}

const ISSUE_PRESETS = [
  "Local 'No Drones' sign posted",
  "Locked gate or private access",
  "New construction or overhead wire",
  "Heavy crowds / active event",
] as const;

export function SpotSheet({
  spot,
  onClose,
  droneClass,
  forecast,
  windLoading,
  windError,
  onRetryWind,
  distanceM,
}: SpotSheetProps) {
  const [copied, setCopied] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [issueReason, setIssueReason] = useState<string>(ISSUE_PRESETS[0]);
  const [issueNote, setIssueNote] = useState("");
  const [reportCopied, setReportCopied] = useState(false);

  const p = spot.properties;
  const [lon, lat] = spot.geometry.coordinates;
  const meta = TIER_META[p.tier];
  const color = spotMarkerColor(p.tier, p.kind);
  const symbol = spotBadgeSymbol(p.tier, p.kind);
  const directionsUrl = `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;

  const amenitiesList: { label: string; dist: number }[] = [];
  if (typeof p.amenities.toilet === "number") {
    amenitiesList.push({ label: "Restroom", dist: p.amenities.toilet });
  }
  if (typeof p.amenities.water === "number") {
    amenitiesList.push({ label: "Drinking water", dist: p.amenities.water });
  }
  if (typeof p.amenities.parking === "number") {
    amenitiesList.push({ label: "Parking", dist: p.amenities.parking });
  }

  const nearbyPlaces = p.nearbyPlaces ?? [];

  const handleCopyReport = () => {
    const today = new Date().toISOString().slice(0, 10);
    const fullNote = issueNote.trim()
      ? `${issueReason}: ${issueNote.trim()}`
      : issueReason;
    const overrideEntry = {
      spot_id: p.id,
      force_nofly:
        issueReason.includes("No Drones") || issueReason.includes("Locked"),
      note: fullNote,
      reported_at: today,
    };
    const text = [
      `Drone Out Spot Report`,
      `Spot: ${p.name} (${p.id})`,
      `Coords: ${lat.toFixed(5)}, ${lon.toFixed(5)}`,
      `Issue: ${fullNote}`,
      ``,
      `pipeline/overrides.json snippet:`,
      JSON.stringify(overrideEntry, null, 2),
    ].join("\n");

    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(text);
      setReportCopied(true);
      setTimeout(() => setReportCopied(false), 2000);
    }
  };

  return (
    <article className={styles.sheet} aria-label={`Details for ${p.name}`}>
      <div className={styles.top}>
        <button type="button" className={styles.back} onClick={onClose}>
          ← All spots
        </button>
        <span className={styles.kindTag}>
          {p.kind === "club_field" ? "FAA Club Field" : "Park / Open Space"}
        </span>
      </div>

      <div className={styles.hero}>
        <div>
          <h2 className={styles.name}>{p.name}</h2>
          <p className={styles.coords}>
            {distanceM !== null ? `${formatDistanceM(distanceM)} away · ` : ""}
            {lat.toFixed(5)}, {lon.toFixed(5)} · Elev {Math.round(p.elevM)} m
          </p>
        </div>
        <div
          className={styles.scoreBox}
          style={{
            backgroundColor: meta.bg,
            borderColor: meta.border,
            color,
          }}
        >
          <span className={styles.scoreValue}>
            {p.score !== null ? p.score : symbol}
          </span>
          <span className={styles.scoreLabel}>
            {p.score !== null ? `${symbol} ${meta.label}` : meta.label}
          </span>
        </div>
      </div>

      <section className={styles.section}>
        <h3 className={styles.heading}>Live wind (next 6 hours)</h3>
        <WindStrip
          forecast={forecast}
          loading={windLoading}
          error={windError}
          droneClass={droneClass}
          onRetry={onRetryWind}
        />
      </section>

      <section className={styles.section}>
        <h3 className={styles.heading}>Why this rating</h3>
        <ReasonList reasons={p.reasons} />
      </section>

      {p.warnings.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Heads up</h3>
          <ul className={styles.warnings}>
            {p.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </section>
      )}

      <section className={styles.section}>
        <h3 className={styles.heading}>Site details</h3>
        <dl className={styles.grid}>
          <div className={styles.metric}>
            <dt>Clear launch circle</dt>
            <dd>
              {p.clearRadiusM > 0
                ? `~${Math.round(p.clearRadiusM * 2)} m across`
                : "N/A"}
            </dd>
          </div>
          <div className={styles.metric}>
            <dt>FAA ceiling</dt>
            <dd>
              {p.faaCeilingFt === null
                ? "400 ft (uncontrolled)"
                : p.faaCeilingFt === 0
                  ? "0 ft (no-fly)"
                  : `${p.faaCeilingFt} ft · LAANC req.`}
            </dd>
          </div>
          <div className={styles.metric}>
            <dt>Tallest bldg (&lt;100 m)</dt>
            <dd>
              {p.maxBldgH100m > 0
                ? `${p.maxBldgH100m.toFixed(0)} m${p.bldgHEstimated ? " (est.)" : ""}`
                : "None mapped"}
            </dd>
          </div>
          <div className={styles.metric}>
            <dt>Trees (&lt;50 m)</dt>
            <dd>{p.nTrees50m} mapped</dd>
          </div>
          <div className={styles.metric}>
            <dt>Nearest power line</dt>
            <dd>
              {typeof p.distPowerLineM === "number"
                ? formatDistanceM(p.distPowerLineM)
                : ">500 m"}
            </dd>
          </div>
          <div className={styles.metric}>
            <dt>Launch slope (p90)</dt>
            <dd>{p.slopeP90Deg.toFixed(1)}°</dd>
          </div>
          <div className={styles.metric}>
            <dt>Ground surface</dt>
            <dd>{p.surface}</dd>
          </div>
          <div className={styles.metric}>
            <dt>NWS forecast cell</dt>
            <dd>
              {p.nwsGrid.office} {p.nwsGrid.x},{p.nwsGrid.y}
            </dd>
          </div>
        </dl>
      </section>

      {amenitiesList.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Nearby amenities</h3>
          <div className={styles.chips}>
            {amenitiesList.map((a) => (
              <span key={a.label} className={styles.chip}>
                {a.label}: {formatDistanceM(a.dist)}
              </span>
            ))}
          </div>
        </section>
      )}

      {nearbyPlaces.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Nearby after your flight</h3>
          <ul className={styles.placesList}>
            {nearbyPlaces.map((pl) => (
              <li key={`${pl.name}-${pl.distanceM}`} className={styles.placeRow}>
                <span className={styles.placeName}>{pl.name}</span>
                <span className={styles.placeMeta}>
                  {pl.category} · {formatDistanceM(pl.distanceM)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className={styles.actions}>
        <a
          className={styles.primaryBtn}
          href={directionsUrl}
          target="_blank"
          rel="noopener noreferrer"
        >
          Directions ↗
        </a>
        <button
          type="button"
          className={styles.secondaryBtn}
          onClick={() => {
            if (typeof navigator !== "undefined" && navigator.clipboard) {
              void navigator.clipboard.writeText(window.location.href);
              setCopied(true);
              setTimeout(() => setCopied(false), 1800);
            }
          }}
        >
          {copied ? "Copied ✓" : "Copy link"}
        </button>
        <a
          className={styles.secondaryBtn}
          href="https://www.faa.gov/uas/getting_started/b4ufly"
          target="_blank"
          rel="noopener noreferrer"
        >
          B4UFLY ↗
        </a>
      </div>

      <section className={styles.reportBox}>
        <button
          type="button"
          className={styles.reportToggle}
          aria-expanded={reportOpen}
          onClick={() => setReportOpen((o) => !o)}
        >
          {reportOpen ? "Hide issue report ▴" : "Spot outdated? Report an issue ▾"}
        </button>

        {reportOpen && (
          <div className={styles.reportBody}>
            <p className={styles.reportHint}>
              Saw a new “No Drones” sign, locked gate, or construction? Copy a
              ground-truth report to add to <code>pipeline/overrides.json</code>.
            </p>
            <label className={styles.reportLabel}>
              Issue type
              <select
                className={styles.reportSelect}
                value={issueReason}
                onChange={(e) => setIssueReason(e.target.value)}
              >
                {ISSUE_PRESETS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </label>
            <label className={styles.reportLabel}>
              Details (optional)
              <input
                type="text"
                className={styles.reportInput}
                placeholder="e.g. Fence up on south field through June"
                value={issueNote}
                onChange={(e) => setIssueNote(e.target.value)}
              />
            </label>
            <button
              type="button"
              className={styles.reportBtn}
              onClick={handleCopyReport}
            >
              {reportCopied
                ? "Report & override JSON copied ✓"
                : "Copy ground-truth report"}
            </button>
          </div>
        )}
      </section>

      <p className={styles.disclaimer}>
        Suitability estimate only — not legal flight permission. Always check
        local park rules, active TFRs, and line-of-sight conditions before
        takeoff.
      </p>
    </article>
  );
}
