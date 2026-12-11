import {
  DRONE_CLASS_META,
  evaluateHourFlyability,
  findBestFlightWindow,
  type DroneClass,
  type WindStatus,
} from "../lib/flyability";
import type { GridForecast } from "../lib/wind";
import styles from "./WindStrip.module.css";

interface WindStripProps {
  forecast: GridForecast | undefined;
  loading: boolean;
  error: string | undefined;
  droneClass: DroneClass;
  onRetry: () => void;
}

const STATUS_LABEL: Record<WindStatus, string> = {
  good: "Good wind",
  marginal: "Marginal wind",
  nofly: "Too windy",
};

const STATUS_SYMBOL: Record<WindStatus, string> = {
  good: "✓",
  marginal: "!",
  nofly: "✕",
};

function formatHour(ms: number, index?: number): string {
  if (index === 0) return "Now";
  return new Date(ms).toLocaleTimeString([], {
    hour: "numeric",
  });
}

export function WindStrip({
  forecast,
  loading,
  error,
  droneClass,
  onRetry,
}: WindStripProps) {
  const classMeta = DRONE_CLASS_META[droneClass];

  if (loading && !forecast) {
    return (
      <div className={styles.box} aria-busy="true">
        <p className={styles.loading}>Fetching live NOAA/NWS wind forecast…</p>
      </div>
    );
  }

  if (error && !forecast) {
    return (
      <div className={`${styles.box} ${styles.errorBox}`} role="alert">
        <p className={styles.errorText}>
          Wind unavailable — check a forecast before flying.
        </p>
        <button type="button" className={styles.retryBtn} onClick={onRetry}>
          Retry
        </button>
      </div>
    );
  }

  if (!forecast || forecast.hours.length === 0) {
    return null;
  }

  const nowHour = forecast.hours[0]!;
  const nowEval = evaluateHourFlyability(nowHour, droneClass);
  const bestWindow = findBestFlightWindow(forecast.hours, droneClass);
  const stripHours = forecast.hours.slice(0, 6);

  return (
    <div className={styles.box}>
      <div className={styles.summary}>
        <span className={`${styles.statusPill} ${styles[nowEval.status]}`}>
          <span aria-hidden="true">{STATUS_SYMBOL[nowEval.status]}</span>
          <span>
            {STATUS_LABEL[nowEval.status]} ({classMeta.label})
          </span>
        </span>
        <span className={styles.currentNums}>
          {nowHour.speedMph !== null ? `${nowHour.speedMph}` : "–"}
          {nowHour.gustMph !== null ? ` / ${nowHour.gustMph}` : ""} mph
          {nowHour.dirCompass ? ` ${nowHour.dirCompass}` : ""}
        </span>
      </div>

      <div className={styles.bestWindow}>
        {bestWindow ? (
          <span>
            <strong>Best daylight window (12h):</strong>{" "}
            {bestWindow.isNow ? "Now" : formatHour(bestWindow.startMs)}–
            {formatHour(bestWindow.endMs)} · gusts ≤ {bestWindow.maxGustMph} mph
          </span>
        ) : (
          <span>
            <strong>Next 12h:</strong> No calm daylight window for{" "}
            {classMeta.label}
          </span>
        )}
      </div>

      {nowEval.alerts.length > 0 && (
        <ul className={styles.alerts}>
          {nowEval.alerts.map((a, i) => (
            <li key={i}>{a}</li>
          ))}
        </ul>
      )}

      <div
        className={styles.strip}
        role="list"
        aria-label="6-hour wind forecast"
      >
        {stripHours.map((h, i) => {
          const ev = evaluateHourFlyability(h, droneClass);
          return (
            <div key={h.timeMs} className={styles.slot} role="listitem">
              <span className={styles.hour}>{formatHour(h.timeMs, i)}</span>
              <span className={`${styles.chip} ${styles[ev.status]}`}>
                {ev.effectiveMph !== null ? `${ev.effectiveMph}` : "–"}
                <small> mph</small>
              </span>
              <span className={styles.sub}>
                {h.dirCompass ?? "–"} · {h.tempF !== null ? `${h.tempF}°` : "–"}
              </span>
              <span className={styles.precip}>
                {h.precipPct !== null ? `${h.precipPct}% rain` : ""}
              </span>
            </div>
          );
        })}
      </div>

      <p className={styles.footnote}>
        NOAA/NWS {forecast.gridKey} surface wind (33 ft) — expect stronger gusts
        at flight altitude. {classMeta.label} limits: &lt;{classMeta.goodMax}{" "}
        good, {classMeta.goodMax}–{classMeta.marginalMax} marginal, &gt;
        {classMeta.marginalMax} mph no-fly.
      </p>
    </div>
  );
}
