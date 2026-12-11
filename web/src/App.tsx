import { useMemo, useState } from "react";
import { Legend } from "./components/Legend";
import { SpotList } from "./components/SpotList";
import { SpotSheet } from "./components/SpotSheet";
import { TopBar, type TierFilter } from "./components/TopBar";
import { useSpots } from "./hooks/useSpots";
import { MapView } from "./map/MapView";
import styles from "./App.module.css";

export function App() {
  const { spots, overlays, meta, tilesBaseUrl, loading, error } = useSpots();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<TierFilter>("all");

  const counts = useMemo(() => {
    const out: Record<TierFilter, number> = {
      all: spots.length,
      great: 0,
      ok: 0,
      club: 0,
      nofly: 0,
    };
    for (const s of spots) {
      if (s.properties.tier === "great") out.great += 1;
      if (s.properties.tier === "ok") out.ok += 1;
      if (s.properties.tier === "nofly") out.nofly += 1;
      if (s.properties.kind === "club_field") out.club += 1;
    }
    return out;
  }, [spots]);

  const filteredSpots = useMemo(() => {
    const q = query.trim().toLowerCase();
    return spots.filter((s) => {
      const p = s.properties;
      if (filter === "great" && p.tier !== "great") return false;
      if (filter === "ok" && p.tier !== "ok") return false;
      if (filter === "nofly" && p.tier !== "nofly") return false;
      if (filter === "club" && p.kind !== "club_field") return false;
      if (q && !p.name.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [spots, filter, query]);

  const selectedSpot = useMemo(
    () => spots.find((s) => s.properties.id === selectedId) ?? null,
    [spots, selectedId],
  );

  return (
    <div className={styles.shell}>
      <TopBar
        query={query}
        onQueryChange={setQuery}
        filter={filter}
        onFilterChange={setFilter}
        counts={counts}
      />

      {error ? (
        <main className={styles.status}>
          <p>Could not load map data: {error}</p>
        </main>
      ) : loading || !tilesBaseUrl ? (
        <main className={styles.status}>
          <p>Loading Fort Collins spots…</p>
        </main>
      ) : (
        <main className={styles.workspace}>
          <aside className={styles.sidebar} aria-label="Spots panel">
            {selectedSpot ? (
              <SpotSheet
                spot={selectedSpot}
                onClose={() => setSelectedId(null)}
              />
            ) : (
              <>
                <div className={styles.listHeader}>
                  <span>
                    Showing <strong>{filteredSpots.length}</strong> of{" "}
                    {spots.length} spots
                  </span>
                  {meta && (
                    <span className={styles.release}>
                      Overture {meta.overtureRelease}
                    </span>
                  )}
                </div>
                <SpotList
                  spots={filteredSpots}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                />
              </>
            )}
          </aside>

          <section className={styles.mapPane}>
            <MapView
              tilesBaseUrl={tilesBaseUrl}
              spots={filteredSpots}
              overlays={overlays}
              selectedSpot={selectedSpot}
              onSelectSpot={setSelectedId}
            />
            <Legend />
          </section>
        </main>
      )}
    </div>
  );
}
