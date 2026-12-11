import { useEffect, useMemo, useState } from "react";
import { AboutPanel } from "./components/AboutPanel";
import { LayerToggle, type LayerVisibility } from "./components/LayerToggle";
import { Legend } from "./components/Legend";
import { Onboarding } from "./components/Onboarding";
import { SpotList } from "./components/SpotList";
import { SpotSheet } from "./components/SpotSheet";
import { TopBar, type TierFilter } from "./components/TopBar";
import { useGeolocation } from "./hooks/useGeolocation";
import { useSpots } from "./hooks/useSpots";
import { useWind } from "./hooks/useWind";
import { distanceMeters } from "./lib/distance";
import { evaluateHourFlyability, type DroneClass } from "./lib/flyability";
import { parseHashState, serializeHashState } from "./lib/url";
import { gridKey } from "./lib/wind";
import { MapView } from "./map/MapView";
import styles from "./App.module.css";

type SortMode = "score" | "distance";
type MobileSheetMode = "peek" | "half" | "full";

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
  const geo = useGeolocation();

  const initialUrl = useMemo(() => parseHashState(window.location.hash), []);
  const [selectedId, setSelectedId] = useState<string | null>(
    initialUrl.spotId,
  );
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<TierFilter>(initialUrl.filter);
  const [droneClass, setDroneClass] = useState<DroneClass>(
    initialUrl.droneClass,
  );
  const [flyableNow, setFlyableNow] = useState(initialUrl.flyableNow);
  const [sortMode, setSortMode] = useState<SortMode>("score");
  const [aboutOpen, setAboutOpen] = useState(false);
  const [mobileSheet, setMobileSheet] = useState<MobileSheetMode>("half");
  const [layers, setLayers] = useState<LayerVisibility>({
    faaGrid: true,
    naturalAreas: true,
    stadiumRing: true,
    obstacles: false,
  });

  // Switch to distance sort automatically when user clicks "Near me" and location resolves
  useEffect(() => {
    if (geo.location) {
      setSortMode("distance");
    }
  }, [geo.location]);

  // Sync key state to URL hash for shareable spot links
  useEffect(() => {
    const nextHash = serializeHashState({
      spotId: selectedId,
      droneClass,
      flyableNow,
      filter,
    });
    if (window.location.hash !== nextHash) {
      const nextUrl = `${window.location.pathname}${window.location.search}${nextHash}`;
      window.history.replaceState(null, "", nextUrl);
    }
  }, [selectedId, droneClass, flyableNow, filter]);

  // Respond to manual hash navigation (browser back/forward)
  useEffect(() => {
    const onHashChange = () => {
      const parsed = parseHashState(window.location.hash);
      setSelectedId(parsed.spotId);
      setDroneClass(parsed.droneClass);
      setFlyableNow(parsed.flyableNow);
      setFilter(parsed.filter);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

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

  const distancesById = useMemo(() => {
    const out: Record<string, number> = {};
    if (!geo.location) return out;
    for (const s of spots) {
      const [lon, lat] = s.geometry.coordinates;
      out[s.properties.id] = distanceMeters(
        geo.location.lon,
        geo.location.lat,
        lon,
        lat,
      );
    }
    return out;
  }, [spots, geo.location]);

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
    const list = spots.filter((s) => {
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

    if (sortMode === "distance" && geo.location) {
      return [...list].sort(
        (a, b) =>
          (distancesById[a.properties.id] ?? Infinity) -
          (distancesById[b.properties.id] ?? Infinity),
      );
    }
    return list;
  }, [
    spots,
    filter,
    query,
    flyableNow,
    forecasts,
    droneClass,
    sortMode,
    geo.location,
    distancesById,
  ]);

  const selectedGridKey = selectedSpot
    ? gridKey(selectedSpot.properties.nwsGrid)
    : null;

  const handleSelectSpot = (id: string) => {
    setSelectedId(id);
    setMobileSheet((prev) => (prev === "peek" ? "half" : prev));
  };

  const cycleMobileSheet = () => {
    setMobileSheet((prev) =>
      prev === "peek" ? "half" : prev === "half" ? "full" : "peek",
    );
  };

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
        locating={geo.loading}
        hasLocation={geo.location !== null}
        onLocate={geo.locate}
        onOpenAbout={() => setAboutOpen(true)}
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
          <aside
            className={`${styles.sidebar} ${styles[`sheet_${mobileSheet}`]}`}
            aria-label="Spots panel"
          >
            <button
              type="button"
              className={styles.sheetHandle}
              onClick={cycleMobileSheet}
              aria-label="Resize spots sheet"
            >
              <span className={styles.grabber} aria-hidden="true" />
              <span className={styles.handleLabel}>
                {mobileSheet === "full"
                  ? "Show map"
                  : mobileSheet === "peek"
                    ? `Expand spots (${filteredSpots.length})`
                    : "Expand full sheet"}
              </span>
            </button>

            {apiUnavailable && (
              <div className={styles.windBanner} role="status">
                Wind unavailable — showing static suitability scores without
                live wind.
              </div>
            )}

            {geo.error && (
              <div className={styles.geoBanner} role="status">
                {geo.error}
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
                distanceM={distancesById[selectedSpot.properties.id] ?? null}
              />
            ) : (
              <>
                <div className={styles.listHeader}>
                  <span>
                    Showing <strong>{filteredSpots.length}</strong> of{" "}
                    {spots.length}
                    {flyableNow ? " (flyable now)" : ""}
                  </span>
                  {geo.location ? (
                    <div
                      className={styles.sortToggle}
                      role="group"
                      aria-label="Sort spots"
                    >
                      <button
                        type="button"
                        className={sortMode === "score" ? styles.sortOn : ""}
                        onClick={() => setSortMode("score")}
                      >
                        Top score
                      </button>
                      <button
                        type="button"
                        className={sortMode === "distance" ? styles.sortOn : ""}
                        onClick={() => setSortMode("distance")}
                      >
                        Nearest
                      </button>
                    </div>
                  ) : (
                    meta && (
                      <span className={styles.release}>
                        Overture {meta.overtureRelease}
                      </span>
                    )
                  )}
                </div>
                <SpotList
                  spots={filteredSpots}
                  selectedId={selectedId}
                  onSelect={handleSelectSpot}
                  forecasts={forecasts}
                  droneClass={droneClass}
                  distancesById={distancesById}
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
              onSelectSpot={handleSelectSpot}
              layers={layers}
              userLocation={geo.location}
            />
            <LayerToggle layers={layers} onChange={setLayers} />
            <Onboarding />
            <Legend layers={layers} />
          </section>
        </main>
      )}

      {aboutOpen && (
        <AboutPanel meta={meta} onClose={() => setAboutOpen(false)} />
      )}
    </div>
  );
}
