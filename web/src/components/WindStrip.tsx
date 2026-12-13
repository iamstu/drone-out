import type { ReactElement } from "react";
import type { GridWindEntry } from "../hooks/useWind";
import {
  DRONE_CLASS_META,
  WIND_STATUS_META,
  evaluateHourFlyability,
  findBestFlightWindow,
  type DroneClass,
} from "../lib/flyability";
import type { HourlyWind } from "../lib/wind";
import styles from "./WindStrip.module.css";

interface WindStripProps {
  windEntry: GridWindEntry | undefined;
  droneClass: DroneClass;
  onRetry: () => void;
}

function formatHour(timestampMs: number): string {
  return new Date(timestampMs).toLocaleTimeString([], { hour: "numeric" });
}

function formatCurrentWind(hour: HourlyWind): string {
  const speed = hour.speedMph !== null ? `${hour.speedMph}` : "-";
  const gust = hour.gustMph !== null ? ` / ${hour.gustMph}` : "";
  const compassDirection = hour.dirCompass ? ` ${hour.dirCompass}` : "";
  return `${speed}${gust} mph${compassDirection}`;
}

function WindHourSlot({
  hour,
  isNow,
  droneClass,
}: {
  hour: HourlyWind;
  isNow: boolean;
  droneClass: DroneClass;
}): ReactElement {
  const evalResult = evaluateHourFlyability(hour, droneClass);
  return (
    <div className={styles.slot} role="listitem">
      <span className={styles.hour}>
        {isNow ? "Now" : formatHour(hour.timeMs)}
      </span>
      <span className={`${styles.chip} ${styles[evalResult.status]}`}>
        {evalResult.effectiveMph !== null ? `${evalResult.effectiveMph}` : "-"}
        <small> mph</small>
      </span>
      <span className={styles.sub}>
        {hour.dirCompass ?? "-"} |{" "}
        {hour.tempF !== null ? `${hour.tempF}\u00B0` : "-"}
      </span>
      <span className={styles.precip}>
        {hour.precipPct !== null ? `${hour.precipPct}% rain` : ""}
      </span>
    </div>
  );
}

function BestWindowCallout({
  hours,
  droneClass,
}: {
  hours: HourlyWind[];
  droneClass: DroneClass;
}): ReactElement {
  const bestWindow = findBestFlightWindow(hours, droneClass);
  if (!bestWindow) {
    return (
      <div className={styles.bestWindow}>
        <span>
          <strong>Next 12h:</strong> No calm daylight window for{" "}
          {DRONE_CLASS_META[droneClass].label}
        </span>
      </div>
    );
  }
  const startLabel = bestWindow.isNow ? "Now" : formatHour(bestWindow.startMs);
  return (
    <div className={styles.bestWindow}>
      <span>
        <strong>Best daylight window (12h):</strong> {startLabel}-
        {formatHour(bestWindow.endMs)} | gusts &lt;= {bestWindow.maxGustMph} mph
      </span>
    </div>
  );
}

export function WindStrip({
  windEntry,
  droneClass,
  onRetry,
}: WindStripProps): ReactElement | null {
  if (!windEntry) return null;

  if (windEntry.status === "loading") {
    return (
      <div className={styles.box} aria-busy="true">
        <p className={styles.loading}>
          Fetching live NOAA/NWS wind forecast...
        </p>
      </div>
    );
  }

  if (windEntry.status === "error") {
    return (
      <div className={`${styles.box} ${styles.errorBox}`} role="alert">
        <p className={styles.errorText}>
          Wind unavailable - check a forecast before flying.
        </p>
        <button type="button" className={styles.retryBtn} onClick={onRetry}>
          Retry
        </button>
      </div>
    );
  }

  const { forecast } = windEntry;
  const nowHour = forecast.hours[0];
  if (!nowHour) return null;

  const classMeta = DRONE_CLASS_META[droneClass];
  const currentEvaluation = evaluateHourFlyability(nowHour, droneClass);
  const stripHours = forecast.hours.slice(0, 6);

  return (
    <div className={styles.box}>
      <div className={styles.summary}>
        <span
          className={`${styles.statusPill} ${styles[currentEvaluation.status]}`}
        >
          <span aria-hidden="true">
            {WIND_STATUS_META[currentEvaluation.status].symbol}
          </span>
          <span>
            {WIND_STATUS_META[currentEvaluation.status].label} (
            {classMeta.label})
          </span>
        </span>
        <span className={styles.currentNums}>{formatCurrentWind(nowHour)}</span>
      </div>

      <BestWindowCallout hours={forecast.hours} droneClass={droneClass} />

      {currentEvaluation.alerts.length > 0 && (
        <ul className={styles.alerts}>
          {currentEvaluation.alerts.map((alert) => (
            <li key={alert}>{alert}</li>
          ))}
        </ul>
      )}

      <div
        className={styles.strip}
        role="list"
        aria-label="6-hour wind forecast"
      >
        {stripHours.map((hour, index) => (
          <WindHourSlot
            key={hour.timeMs}
            hour={hour}
            isNow={index === 0}
            droneClass={droneClass}
          />
        ))}
      </div>

      <p className={styles.footnote}>
        NOAA/NWS {forecast.gridKey} surface wind (33 ft) - expect stronger gusts
        at flight altitude. {classMeta.label} limits: &lt;{classMeta.goodMax}{" "}
        good, {classMeta.goodMax}-{classMeta.marginalMax} marginal, &gt;
        {classMeta.marginalMax} mph no-fly.
      </p>
    </div>
  );
}
