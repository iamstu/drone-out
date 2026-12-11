import styles from "./TopBar.module.css";

export type TierFilter = "all" | "great" | "ok" | "club" | "nofly";

interface TopBarProps {
  query: string;
  onQueryChange: (value: string) => void;
  filter: TierFilter;
  onFilterChange: (filter: TierFilter) => void;
  counts: Record<TierFilter, number>;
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
