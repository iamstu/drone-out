import type { ReactElement } from "react";
import { useCopyFeedback } from "../hooks/useCopyFeedback";
import type { GridWindEntry } from "../hooks/useWind";
import { URLS } from "../lib/constants";
import { formatDistanceM } from "../lib/distance";
import type { DroneClass } from "../lib/flyability";
import { TIER_META, spotBadgeSymbol, spotMarkerColor } from "../lib/tiers";
import type { Amenities, SpotFeature } from "../types/spot";
import { ReasonList } from "./ReasonList";
import { SpotMetrics } from "./SpotMetrics";
import { SpotReportBox } from "./SpotReportBox";
import { WindStrip } from "./WindStrip";
import styles from "./SpotSheet.module.css";

interface SpotSheetProps {
  spot: SpotFeature;
  onClose: () => void;
  droneClass: DroneClass;
  windEntry: GridWindEntry | undefined;
  onRetryWind: () => void;
  distanceM: number | null;
}

const AMENITY_FIELDS: { key: keyof Amenities; label: string }[] = [
  { key: "toilet", label: "Restroom" },
  { key: "water", label: "Drinking water" },
  { key: "parking", label: "Parking" },
];

export function SpotSheet({
  spot,
  onClose,
  droneClass,
  windEntry,
  onRetryWind,
  distanceM,
}: SpotSheetProps): ReactElement {
  const { copied, copy } = useCopyFeedback();

  const props = spot.properties;
  const [lon, lat] = spot.geometry.coordinates;
  const meta = TIER_META[props.tier];
  const color = spotMarkerColor(props.tier, props.kind);
  const symbol = spotBadgeSymbol(props.tier, props.kind);
  const directionsUrl = `${URLS.googleMapsDirectionsBase}&destination=${lat},${lon}`;

  const amenitiesList = AMENITY_FIELDS.flatMap(({ key, label }) => {
    const distanceMeters = props.amenities[key];
    return typeof distanceMeters === "number"
      ? [{ label, distanceMeters }]
      : [];
  });
  const nearbyPlaces = props.nearbyPlaces ?? [];

  return (
    <article className={styles.sheet} aria-label={`Details for ${props.name}`}>
      <div className={styles.top}>
        <button type="button" className={styles.back} onClick={onClose}>
          &larr; All spots
        </button>
        <span className={styles.kindTag}>
          {props.kind === "club_field" ? "FAA Club Field" : "Park / Open Space"}
        </span>
      </div>

      <div className={styles.hero}>
        <div>
          <h2 className={styles.name}>{props.name}</h2>
          <p className={styles.coords}>
            {distanceM !== null ? `${formatDistanceM(distanceM)} away | ` : ""}
            {lat.toFixed(5)}, {lon.toFixed(5)} | Elev {Math.round(props.elevM)}{" "}
            m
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
            {props.score !== null ? props.score : symbol}
          </span>
          <span className={styles.scoreLabel}>
            {props.score !== null ? `${symbol} ${meta.label}` : meta.label}
          </span>
        </div>
      </div>

      <section className={styles.section}>
        <h3 className={styles.heading}>Live wind (next 6 hours)</h3>
        <WindStrip
          windEntry={windEntry}
          droneClass={droneClass}
          onRetry={onRetryWind}
        />
      </section>

      <section className={styles.section}>
        <h3 className={styles.heading}>Why this rating</h3>
        <ReasonList reasons={props.reasons} />
      </section>

      {props.warnings.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Heads up</h3>
          <ul className={styles.warnings}>
            {props.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </section>
      )}

      <section className={styles.section}>
        <h3 className={styles.heading}>Site details</h3>
        <SpotMetrics props={props} />
      </section>

      {amenitiesList.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Nearby amenities</h3>
          <div className={styles.chips}>
            {amenitiesList.map((amenity) => (
              <span key={amenity.label} className={styles.chip}>
                {amenity.label}: {formatDistanceM(amenity.distanceMeters)}
              </span>
            ))}
          </div>
        </section>
      )}

      {nearbyPlaces.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.heading}>Nearby after your flight</h3>
          <ul className={styles.placesList}>
            {nearbyPlaces.map((place) => (
              <li
                key={`${place.name}-${place.distanceM}`}
                className={styles.placeRow}
              >
                <span className={styles.placeName}>{place.name}</span>
                <span className={styles.placeMeta}>
                  {place.category} | {formatDistanceM(place.distanceM)}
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
          Directions &#x2197;
        </a>
        <button
          type="button"
          className={styles.secondaryBtn}
          onClick={() => copy(window.location.href)}
        >
          {copied ? "Copied \u2713" : "Copy link"}
        </button>
        <a
          className={styles.secondaryBtn}
          href={URLS.b4ufly}
          target="_blank"
          rel="noopener noreferrer"
        >
          B4UFLY &#x2197;
        </a>
      </div>

      <SpotReportBox
        spotId={props.id}
        spotName={props.name}
        lon={lon}
        lat={lat}
      />

      <p className={styles.disclaimer}>
        Suitability estimate only - not legal flight permission. Always check
        local park rules, active TFRs, and line-of-sight conditions before
        takeoff.
      </p>
    </article>
  );
}
