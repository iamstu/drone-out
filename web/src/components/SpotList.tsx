import type { ReactElement } from "react";
import { formatDistanceM } from "../lib/distance";
import {
  WIND_STATUS_META,
  evaluateHourFlyability,
  type DroneClass,
} from "../lib/flyability";
import { formatClearDiameter, formatFaaCeiling } from "../lib/format";
import { TIER_META, spotBadgeSymbol, spotMarkerColor } from "../lib/tiers";
import { gridKey, type GridForecast } from "../lib/wind";
import type { SpotFeature } from "../types/spot";
import styles from "./SpotList.module.css";

interface SpotListProps {
  spots: SpotFeature[];
  onSelect: (spotId: string) => void;
  forecasts: Record<string, GridForecast>;
  droneClass: DroneClass;
  distancesById: Record<string, number>;
}

interface SpotCardProps {
  spot: SpotFeature;
  forecast: GridForecast | undefined;
  droneClass: DroneClass;
  distanceM: number | undefined;
  onSelect: (spotId: string) => void;
}

const WIND_CHIP_CLASS = {
  good: styles.windGood,
  marginal: styles.windMarginal,
  nofly: styles.windNofly,
} as const;

function SpotWindChip({
  forecast,
  droneClass,
}: {
  forecast: GridForecast | undefined;
  droneClass: DroneClass;
}): ReactElement | null {
  const nowHour = forecast?.hours[0];
  const windEvaluation = nowHour
    ? evaluateHourFlyability(nowHour, droneClass)
    : null;
  if (!windEvaluation || windEvaluation.effectiveMph === null) return null;
  return (
    <span
      className={`${styles.windChip} ${WIND_CHIP_CLASS[windEvaluation.status]}`}
    >
      {WIND_STATUS_META[windEvaluation.status].symbol}{" "}
      {windEvaluation.effectiveMph} mph
    </span>
  );
}

function SpotCard({
  spot,
  forecast,
  droneClass,
  distanceM,
  onSelect,
}: SpotCardProps): ReactElement {
  const props = spot.properties;
  const meta = TIER_META[props.tier];
  const topReason = props.reasons[0]?.text;

  return (
    <li>
      <button
        type="button"
        className={styles.card}
        onClick={() => onSelect(props.id)}
      >
        <div className={styles.row}>
          <span className={styles.name}>{props.name}</span>
          <span
            className={styles.badge}
            style={{ backgroundColor: spotMarkerColor(props.tier, props.kind) }}
          >
            <span aria-hidden="true">
              {spotBadgeSymbol(props.tier, props.kind)}
            </span>
            <span>{props.score !== null ? `${props.score}` : meta.label}</span>
          </span>
        </div>

        <div className={styles.metaRow}>
          {props.kind === "club_field" && (
            <span className={styles.tagClub}>FAA Club Field</span>
          )}
          {distanceM !== undefined && (
            <span className={styles.distTag}>
              {formatDistanceM(distanceM)} away
            </span>
          )}
          {props.clearRadiusM > 0 && (
            <span>{formatClearDiameter(props.clearRadiusM)}</span>
          )}
          <span>{formatFaaCeiling(props.faaCeilingFt)}</span>
          <SpotWindChip forecast={forecast} droneClass={droneClass} />
        </div>

        {topReason && <p className={styles.reason}>{topReason}</p>}
      </button>
    </li>
  );
}

export function SpotList({
  spots,
  onSelect,
  forecasts,
  droneClass,
  distancesById,
}: SpotListProps): ReactElement {
  if (spots.length === 0) {
    return (
      <div className={styles.empty}>
        No spots match your filter. Try clearing the search, disabling "Flyable
        now", or choosing "All".
      </div>
    );
  }

  return (
    <ul className={styles.list} aria-label="Launch spots">
      {spots.map((spot) => (
        <SpotCard
          key={spot.properties.id}
          spot={spot}
          forecast={forecasts[gridKey(spot.properties.nwsGrid)]}
          droneClass={droneClass}
          distanceM={distancesById[spot.properties.id]}
          onSelect={onSelect}
        />
      ))}
    </ul>
  );
}
