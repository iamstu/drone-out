import { useCallback, useMemo, useState } from "react";
import {
  fetchGridForecast,
  getCachedGridForecast,
  gridKey,
  type GridForecast,
} from "../lib/wind";
import type { NwsGrid, SpotFeature } from "../types/spot";

/** State machine for a single NWS grid cell; transitions overwrite the entry with no key deletions. */
export type GridWindEntry =
  | { status: "loading" }
  | { status: "ready"; forecast: GridForecast }
  | { status: "error"; message: string };

/** Live NOAA/NWS forecast state keyed by gridKey ("OFFICE/x,y"). */
interface WindHookState {
  entries: Record<string, GridWindEntry>; // Per-grid loading / ready / error state
  forecasts: Record<string, GridForecast>; // Ready forecasts derived from entries
  isLoading: boolean; // True while any grid request is in flight
  apiUnavailable: boolean; // True when every attempted grid failed; disables "Flyable now"
  loadForGrid: (grid: NwsGrid) => void; // Fetches one grid cell on spot selection
  loadForSpots: (spots: SpotFeature[]) => void; // Progressively fetches unique grids for Flyable now
}

export function useWind(): WindHookState {
  const [entries, setEntries] = useState<Record<string, GridWindEntry>>({});

  const loadForGrid = useCallback((grid: NwsGrid) => {
    const key = gridKey(grid);
    const cached = getCachedGridForecast(grid);
    if (cached) {
      setEntries((previous) =>
        previous[key]?.status === "ready"
          ? previous
          : { ...previous, [key]: { status: "ready", forecast: cached } },
      );
      return;
    }

    setEntries((previous) =>
      previous[key]?.status === "loading"
        ? previous
        : { ...previous, [key]: { status: "loading" } },
    );

    void fetchGridForecast(grid)
      .then((forecast) => {
        setEntries((previous) => ({
          ...previous,
          [key]: { status: "ready", forecast },
        }));
      })
      .catch((caughtError: unknown) => {
        const message =
          caughtError instanceof Error
            ? caughtError.message
            : "NWS wind request failed";
        setEntries((previous) => ({
          ...previous,
          [key]: { status: "error", message },
        }));
      });
  }, []);

  const loadForSpots = useCallback(
    (spots: SpotFeature[]) => {
      const seen = new Set<string>();
      for (const spot of spots) {
        if (spot.properties.tier === "nofly") continue;
        const key = gridKey(spot.properties.nwsGrid);
        if (seen.has(key)) continue;
        seen.add(key);
        loadForGrid(spot.properties.nwsGrid);
      }
    },
    [loadForGrid],
  );

  const forecasts = useMemo(() => {
    const ready: Record<string, GridForecast> = {};
    for (const [key, entry] of Object.entries(entries)) {
      if (entry.status === "ready") ready[key] = entry.forecast;
    }
    return ready;
  }, [entries]);

  const values = Object.values(entries);
  const isLoading = values.some((entry) => entry.status === "loading");
  const apiUnavailable =
    values.length > 0 && values.every((entry) => entry.status === "error");

  return {
    entries,
    forecasts,
    isLoading,
    apiUnavailable,
    loadForGrid,
    loadForSpots,
  };
}
