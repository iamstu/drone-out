import { useEffect, useMemo, useState } from "react";
import { Legend } from "./components/Legend";
import { SpotList } from "./components/SpotList";
import { SpotSheet } from "./components/SpotSheet";
import { TopBar, type TierFilter } from "./components/TopBar";
import { useSpots } from "./hooks/useSpots";
import { useWind } from "./hooks/useWind";
import { evaluateHourFlyability, type DroneClass } from "./lib/flyability";
import { gridKey } from "./lib/wind";
import { MapView } from "./map/MapView";
import styles from "./App.module.css";

export function App() {
  const { spots, overlays, meta, tilesBaseUrl, loading, error } = useSpots();
  const {
    forecasts,
    errors: windErrors,
    pendingKeys,
    apiUnavailable,
    loadForGrid,
    loadForSpots,
  } = useWind();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<TierFilter>("all");
  const [droneClass, setDroneClass] = useState<DroneClass>("mini");
  const [flyableNow, setFlyableNow] = useState(false);

  const selectedSpot = useMemo(
    () => spots.find((s) => s.properties.id === selectedId) ?? null,
    [spots, selectedId],
  );

  // Fetch live NWS wind whenever a spot is opened
  useEffect(() => {
    if (selectedSpot) {
      loadForGrid(selectedSpot.properties.nwsGrid);
    }
  }, [selectedSpot, loadForGrid]);

  // Fetch unique grid cells progressively when "Flyable now" is toggled ON
  useEffect(() => {
    if (flyableNow && spots.length > 0) {
      loadForSpots(spots);
    }
  }, [flyableNow, spots, loadForSpots]);

  // Auto-disable Flyable now if NWS is completely unreachable
  useEffect(() => {
    if (flyableNow && apiUnavailable) {
      setFlyableNow(false);
    }
  }, [flyableNow, apiUnavailable]);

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
      if (flyableNow) {
        if (p.tier === "nofly") return false;
        const fc = forecasts[gridKey(p.nwsGrid)];
        const nowHour = fc?.hours[0];
        if (nowHour) {
          const ev = evaluateHourFlyability(nowHour, droneClass);
          if (ev.status === "nofly") return false;
        }
      }
      if (filter === "great" && p.tier !== "great") return false;
      if (filter === "ok" && p.tier !== "ok") return false;
      if (filter === "nofly" && p.tier !== "nofly") return false;
      if (filter === "club" && p.kind !== "club_field") return false;
      if (q && !p.name.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [spots, filter, query, flyableNow, forecasts, droneClass]);

  const selectedGridKey = selectedSpot
    ? gridKey(selectedSpot.properties.nwsGrid)
    : null;

  return (
    <div className={styles.shell}>
      <TopBar
        query={query}
        onQueryChange={setQuery}
        filter={filter}
        onFilterChange={setFilter}
        counts={counts}
        droneClass={droneClass}
        onDroneClassChange={setDroneClass}
        flyableNow={flyableNow}
        onFlyableNowChange={setFlyableNow}
        windLoading={pendingKeys.size > 0}
        windUnavailable={apiUnavailable}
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
            {apiUnavailable && (
              <div className={styles.windBanner} role="status">
                Wind unavailable — showing static suitability scores without
                live wind.
              </div>
            )}

            {selectedSpot && selectedGridKey ? (
              <SpotSheet
                spot={selectedSpot}
                onClose={() => setSelectedId(null)}
                droneClass={droneClass}
                forecast={forecasts[selectedGridKey]}
                windLoading={pendingKeys.has(selectedGridKey)}
                windError={windErrors[selectedGridKey]}
                onRetryWind={() => loadForGrid(selectedSpot.properties.nwsGrid)}
              />
            ) : (
              <>
                <div className={styles.listHeader}>
                  <span>
                    Showing <strong>{filteredSpots.length}</strong> of{" "}
                    {spots.length} spots
                    {flyableNow ? " (flyable now)" : ""}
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
                  forecasts={forecasts}
                  droneClass={droneClass}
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
