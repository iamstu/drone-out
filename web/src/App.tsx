import { useEffect, useMemo, useState, type ReactElement } from "react";
import { AboutPanel } from "./components/AboutPanel";
import { LayerToggle, type LayerVisibility } from "./components/LayerToggle";
import { Legend } from "./components/Legend";
import { Onboarding } from "./components/Onboarding";
import { SpotsSidebar, type MobileSheetMode } from "./components/SpotsSidebar";
import { TopBar } from "./components/TopBar";
import { useGeolocation } from "./hooks/useGeolocation";
import { useSpots } from "./hooks/useSpots";
import { useUrlState } from "./hooks/useUrlState";
import { useWind } from "./hooks/useWind";
import { getCityBySlug, type CitySlug } from "./lib/cities";
import { distanceMeters } from "./lib/distance";
import {
  countSpotsByFilter,
  filterAndSortSpots,
  type SortMode,
} from "./lib/filterSpots";
import { gridKey } from "./lib/wind";
import { MapView } from "./map/MapView";
import styles from "./App.module.css";

const DEFAULT_LAYERS: LayerVisibility = {
  faaGrid: true,
  naturalAreas: true,
  stadiumRing: true,
  obstacles: false,
};

function loadStatusMessage(
  error: string | null,
  ready: boolean,
  cityName: string,
): string | null {
  if (error) return `Could not load map data: ${error}`;
  if (!ready) return `Loading ${cityName} spots...`;
  return null;
}

export function App(): ReactElement {
  const {
    city: citySlug,
    setCity,
    selectedId,
    setSelectedId,
    filter,
    setFilter,
    droneClass,
    setDroneClass,
    flyableNow,
    setFlyableNow,
  } = useUrlState();
  const activeCity = getCityBySlug(citySlug);
  const { spots, overlays, meta, tilesBaseUrl, loading, error } =
    useSpots(citySlug);
  const {
    entries: windEntries,
    forecasts,
    isLoading: windLoading,
    apiUnavailable,
    loadForGrid,
    loadForSpots,
  } = useWind();
  const geo = useGeolocation(activeCity.name);

  const [query, setQuery] = useState("");
  const [userSortMode, setUserSortMode] = useState<SortMode | null>(null);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [mobileSheet, setMobileSheet] = useState<MobileSheetMode>("half");
  const [layers, setLayers] = useState<LayerVisibility>(DEFAULT_LAYERS);

  const sortMode: SortMode =
    userSortMode ?? (geo.location ? "distance" : "score");
  const effectiveFlyableNow = flyableNow && !apiUnavailable;

  const selectedSpot = useMemo(
    () => spots.find((spot) => spot.properties.id === selectedId) ?? null,
    [spots, selectedId],
  );

  useEffect(() => {
    if (selectedSpot) loadForGrid(selectedSpot.properties.nwsGrid);
  }, [selectedSpot, loadForGrid]);

  useEffect(() => {
    if (flyableNow && spots.length > 0) loadForSpots(spots);
  }, [flyableNow, spots, loadForSpots]);

  const distancesById = useMemo(() => {
    const map: Record<string, number> = {};
    if (!geo.location) return map;
    for (const spot of spots) {
      const [lon, lat] = spot.geometry.coordinates;
      map[spot.properties.id] = distanceMeters(
        geo.location.lon,
        geo.location.lat,
        lon,
        lat,
      );
    }
    return map;
  }, [spots, geo.location]);

  const counts = useMemo(() => countSpotsByFilter(spots), [spots]);
  const filteredSpots = useMemo(
    () =>
      filterAndSortSpots(spots, {
        filter,
        query,
        flyableNow: effectiveFlyableNow,
        forecasts,
        droneClass,
        sortMode,
        distancesById,
        hasLocation: geo.location !== null,
      }),
    [
      spots,
      filter,
      query,
      effectiveFlyableNow,
      forecasts,
      droneClass,
      sortMode,
      distancesById,
      geo.location,
    ],
  );

  const selectedWindEntry = selectedSpot
    ? windEntries[gridKey(selectedSpot.properties.nwsGrid)]
    : undefined;

  const handleSelectCity = (nextCity: CitySlug): void => {
    setCity(nextCity);
    setQuery("");
  };

  const handleSelectSpot = (spotId: string): void => {
    setSelectedId(spotId);
    setMobileSheet((previousMode) =>
      previousMode === "peek" ? "half" : previousMode,
    );
  };
  const statusMessage = loadStatusMessage(
    error,
    !loading && tilesBaseUrl !== null,
    activeCity.name,
  );

  return (
    <div className={styles.shell}>
      <TopBar
        city={{
          value: citySlug,
          onChange: handleSelectCity,
        }}
        search={{
          query,
          onQueryChange: setQuery,
          filter,
          onFilterChange: setFilter,
          counts,
        }}
        wind={{
          droneClass,
          onDroneClassChange: setDroneClass,
          flyableNow: effectiveFlyableNow,
          onFlyableNowChange: setFlyableNow,
          loading: windLoading,
          unavailable: apiUnavailable,
        }}
        location={{
          locating: geo.loading,
          hasLocation: geo.location !== null,
          onLocate: geo.locate,
        }}
        onOpenAbout={() => setAboutOpen(true)}
      />

      {statusMessage || !tilesBaseUrl ? (
        <main className={styles.status}>
          <p>{statusMessage}</p>
        </main>
      ) : (
        <main className={styles.workspace}>
          <SpotsSidebar
            mobileSheet={mobileSheet}
            onChangeSheet={setMobileSheet}
            list={{
              filteredSpots,
              totalCount: spots.length,
              flyableNow: effectiveFlyableNow,
              sortMode,
              onSortModeChange: setUserSortMode,
              onSelectSpot: handleSelectSpot,
            }}
            selection={{
              spot: selectedSpot,
              windEntry: selectedWindEntry,
              onClose: () => setSelectedId(null),
            }}
            wind={{
              forecasts,
              droneClass,
              apiUnavailable,
              onRetry: loadForGrid,
            }}
            location={{
              hasLocation: geo.location !== null,
              error: geo.error,
              distancesById,
            }}
            meta={meta}
          />

          <section className={styles.mapPane}>
            <MapView
              city={activeCity}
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
            <Legend layers={layers} tierCutoffs={meta?.tierCutoffs} />
          </section>
        </main>
      )}

      {aboutOpen && (
        <AboutPanel
          city={activeCity}
          meta={meta}
          onClose={() => setAboutOpen(false)}
        />
      )}
    </div>
  );
}
