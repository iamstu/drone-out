import type { DroneClass } from "../lib/flyability";
import { DroneClassToggle } from "./DroneClassToggle";
import styles from "./TopBar.module.css";

export type TierFilter = "all" | "great" | "ok" | "club" | "nofly";

interface TopBarProps {
  query: string;
  onQueryChange: (value: string) => void;
  filter: TierFilter;
  onFilterChange: (filter: TierFilter) => void;
  counts: Record<TierFilter, number>;
  droneClass: DroneClass;
  onDroneClassChange: (cls: DroneClass) => void;
  flyableNow: boolean;
  onFlyableNowChange: (enabled: boolean) => void;
  windLoading: boolean;
  windUnavailable: boolean;
}

const FILTERS: { id: TierFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "great", label: "Great" },
  { id: "ok", label: "OK" },
  { id: "club", label: "Club" },
  { id: "nofly", label: "No-fly" },
];

export function TopBar({
  query,
  onQueryChange,
  filter,
  onFilterChange,
  counts,
  droneClass,
  onDroneClassChange,
  flyableNow,
  onFlyableNowChange,
  windLoading,
  windUnavailable,
}: TopBarProps) {
  return (
    <header className={styles.bar}>
      <div className={styles.brand}>
        <span className={styles.logo} aria-hidden="true">
          ◎
        </span>
        <div>
          <h1 className={styles.title}>Drone Out</h1>
          <span className={styles.city}>Fort Collins, CO</span>
        </div>
      </div>

      <div className={styles.controls}>
        <DroneClassToggle value={droneClass} onChange={onDroneClassChange} />

        <button
          type="button"
          className={`${styles.flyNowBtn} ${flyableNow ? styles.flyNowActive : ""}`}
          aria-pressed={flyableNow}
          disabled={windUnavailable}
          title={
            windUnavailable
              ? "Wind unavailable — static scores shown without live wind"
              : "Hide no-fly spots and sites currently too windy for your drone class"
          }
          onClick={() => onFlyableNowChange(!flyableNow)}
        >
          <span aria-hidden="true">{windLoading ? "◌" : "≈"}</span>
          <span>{windLoading ? "Checking wind…" : "Flyable now"}</span>
        </button>

        <input
          type="search"
          className={styles.search}
          placeholder="Search parks or areas…"
          aria-label="Search parks or areas"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
        />

        <nav className={styles.pills} aria-label="Filter spots by rating">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className={`${styles.pill} ${filter === f.id ? styles.active : ""}`}
              aria-pressed={filter === f.id}
              onClick={() => onFilterChange(f.id)}
            >
              {f.label} <span className={styles.count}>{counts[f.id]}</span>
            </button>
          ))}
        </nav>
      </div>
    </header>
  );
}
