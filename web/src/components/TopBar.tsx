import type { ReactElement } from "react";
import type { DroneClass } from "../lib/flyability";
import { DroneClassToggle } from "./DroneClassToggle";
import styles from "./TopBar.module.css";

export type TierFilter = "all" | "great" | "ok" | "club" | "nofly";

interface TopBarSearchProps {
  query: string;
  onQueryChange: (value: string) => void;
  filter: TierFilter;
  onFilterChange: (filter: TierFilter) => void;
  counts: Record<TierFilter, number>;
}

interface TopBarWindProps {
  droneClass: DroneClass;
  onDroneClassChange: (droneClass: DroneClass) => void;
  flyableNow: boolean;
  onFlyableNowChange: (enabled: boolean) => void;
  loading: boolean;
  unavailable: boolean;
}

interface TopBarLocationProps {
  locating: boolean;
  hasLocation: boolean;
  onLocate: () => void;
}

interface TopBarProps {
  search: TopBarSearchProps;
  wind: TopBarWindProps;
  location: TopBarLocationProps;
  onOpenAbout: () => void;
}

const FILTERS: { id: TierFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "great", label: "Great" },
  { id: "ok", label: "OK" },
  { id: "club", label: "Club" },
  { id: "nofly", label: "No-fly" },
];

export function TopBar({
  search,
  wind,
  location,
  onOpenAbout,
}: TopBarProps): ReactElement {
  return (
    <header className={styles.bar}>
      <div className={styles.brand}>
        <span className={styles.logo} aria-hidden="true">
          &#x25CE;
        </span>
        <div>
          <h1 className={styles.title}>Drone Out</h1>
          <span className={styles.city}>Fort Collins, CO</span>
        </div>
      </div>

      <div className={styles.controls}>
        <DroneClassToggle
          value={wind.droneClass}
          onChange={wind.onDroneClassChange}
        />

        <button
          type="button"
          className={`${styles.flyNowBtn} ${wind.flyableNow ? styles.flyNowActive : ""}`}
          aria-pressed={wind.flyableNow}
          disabled={wind.unavailable}
          title={
            wind.unavailable
              ? "Wind unavailable - static scores shown without live wind"
              : "Hide no-fly spots and sites currently too windy for your drone class"
          }
          onClick={() => wind.onFlyableNowChange(!wind.flyableNow)}
        >
          <span aria-hidden="true">{wind.loading ? "\u25CC" : "\u2248"}</span>
          <span>{wind.loading ? "Checking wind..." : "Flyable now"}</span>
        </button>

        <button
          type="button"
          className={`${styles.utilBtn} ${location.hasLocation ? styles.utilActive : ""}`}
          disabled={location.locating}
          onClick={location.onLocate}
          title="Center map and sort spots by distance from your location"
        >
          <span aria-hidden="true">&#x2316;</span>
          <span>{location.locating ? "Locating..." : "Near me"}</span>
        </button>

        <input
          type="search"
          className={styles.search}
          placeholder="Search parks or areas..."
          aria-label="Search parks or areas"
          value={search.query}
          onChange={(event) => search.onQueryChange(event.target.value)}
        />

        <nav className={styles.pills} aria-label="Filter spots by rating">
          {FILTERS.map((option) => (
            <button
              key={option.id}
              type="button"
              className={`${styles.pill} ${search.filter === option.id ? styles.active : ""}`}
              aria-pressed={search.filter === option.id}
              onClick={() => search.onFilterChange(option.id)}
            >
              {option.label}{" "}
              <span className={styles.count}>{search.counts[option.id]}</span>
            </button>
          ))}
        </nav>

        <button
          type="button"
          className={styles.utilBtn}
          onClick={onOpenAbout}
          aria-label="About Drone Out, scoring weights, and data sources"
        >
          About
        </button>
      </div>
    </header>
  );
}
