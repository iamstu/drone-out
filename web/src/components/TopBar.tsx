import { useEffect, useRef, useState, type ReactElement } from "react";
import type { CitySlug } from "../lib/cities";
import type { DroneClass } from "../lib/flyability";
import { CityDropdown } from "./CityDropdown";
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

interface TopBarCityProps {
  value: CitySlug;
  onChange: (city: CitySlug) => void;
}

interface TopBarProps {
  city: TopBarCityProps;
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

function MobileFilterDropdown({
  filter,
  counts,
  onFilterChange,
}: {
  filter: TierFilter;
  counts: Record<TierFilter, number>;
  onFilterChange: (filter: TierFilter) => void;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const activeOption =
    FILTERS.find((option) => option.id === filter) ?? FILTERS[0];

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: MouseEvent): void => {
      if (
        wrapRef.current &&
        event.target instanceof Node &&
        !wrapRef.current.contains(event.target)
      ) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return (): void => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={wrapRef} className={styles.filterDropdown}>
      <button
        type="button"
        className={styles.filterTrigger}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label="Filter spots by rating"
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        <span>
          {activeOption?.label ?? "All"} ({counts[filter]})
        </span>
        <span aria-hidden="true">{open ? "\u25B4" : "\u25BE"}</span>
      </button>

      {open && (
        <div
          className={styles.filterMenu}
          role="listbox"
          aria-label="Filter spots by rating"
        >
          {FILTERS.map((option) => {
            const isSelected = filter === option.id;
            return (
              <button
                key={option.id}
                type="button"
                role="option"
                aria-selected={isSelected}
                className={`${styles.filterOption} ${isSelected ? styles.filterOptionActive : ""}`}
                onClick={() => {
                  onFilterChange(option.id);
                  setOpen(false);
                }}
              >
                <span>{option.label}</span>
                <span className={styles.filterOptionCount}>
                  {counts[option.id]}
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function TopBar({
  city,
  search,
  wind,
  location,
  onOpenAbout,
}: TopBarProps): ReactElement {
  return (
    <header className={styles.bar}>
      <div className={styles.brandRow}>
        <div className={styles.brand}>
          <span className={styles.logo} aria-hidden="true">
            &#x25CE;
          </span>
          <div>
            <h1 className={styles.title}>Drone Out</h1>
            <CityDropdown value={city.value} onChange={city.onChange} />
          </div>
        </div>

        <div className={styles.brandActions}>
          <div className={styles.droneToggleWrap}>
            <DroneClassToggle
              value={wind.droneClass}
              onChange={wind.onDroneClassChange}
            />
          </div>
          <button
            type="button"
            className={`${styles.utilBtn} ${styles.aboutBtn}`}
            onClick={onOpenAbout}
            aria-label="About Drone Out, scoring weights, and data sources"
          >
            About
          </button>
        </div>
      </div>

      <div className={styles.searchRow}>
        <input
          type="search"
          className={styles.search}
          placeholder="Search parks or areas..."
          aria-label="Search parks or areas"
          value={search.query}
          onChange={(event) => search.onQueryChange(event.target.value)}
        />

        <MobileFilterDropdown
          filter={search.filter}
          counts={search.counts}
          onFilterChange={search.onFilterChange}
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
      </div>

      <div className={styles.actionRow}>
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
      </div>
    </header>
  );
}
