import { TIER_META, spotBadgeSymbol, spotMarkerColor } from "../lib/tiers";
import type { SpotFeature } from "../types/spot";
import styles from "./SpotList.module.css";

interface SpotListProps {
  spots: SpotFeature[];
  selectedId: string | null;
  onSelect: (spotId: string) => void;
}

export function SpotList({ spots, selectedId, onSelect }: SpotListProps) {
  if (spots.length === 0) {
    return (
      <div className={styles.empty}>
        No spots match your filter. Try clearing the search or choosing “All”.
      </div>
    );
  }

  return (
    <ul className={styles.list} aria-label="Launch spots">
      {spots.map((spot) => {
        const p = spot.properties;
        const meta = TIER_META[p.tier];
        const color = spotMarkerColor(p.tier, p.kind);
        const symbol = spotBadgeSymbol(p.tier, p.kind);
        const topReason = p.reasons[0]?.text;
        const isSelected = p.id === selectedId;

        return (
          <li key={p.id}>
            <button
              type="button"
              className={`${styles.card} ${isSelected ? styles.selected : ""}`}
              onClick={() => onSelect(p.id)}
            >
              <div className={styles.row}>
                <span className={styles.name}>{p.name}</span>
                <span
                  className={styles.badge}
                  style={{
                    backgroundColor: color,
                  }}
                >
                  <span aria-hidden="true">{symbol}</span>
                  <span>
                    {p.score !== null ? `${p.score}` : meta.label}
                  </span>
                </span>
              </div>

              <div className={styles.metaRow}>
                {p.kind === "club_field" && (
                  <span className={styles.tagClub}>FAA Club Field</span>
                )}
                {p.clearRadiusM > 0 && (
                  <span>~{Math.round(p.clearRadiusM * 2)} m clear</span>
                )}
                <span>
                  {p.faaCeilingFt === null
                    ? "400 ft (uncontrolled)"
                    : p.faaCeilingFt === 0
                      ? "0 ft FAA ceiling"
                      : `${p.faaCeilingFt} ft · LAANC`}
                </span>
              </div>

              {topReason && <p className={styles.reason}>{topReason}</p>}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
