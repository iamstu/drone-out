import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchGridForecast,
  getCachedGridForecast,
  gridKey,
  type GridForecast,
} from "../lib/wind";
import type { NwsGrid, SpotFeature } from "../types/spot";

export interface WindHookState {
  forecasts: Record<string, GridForecast>;
  errors: Record<string, string>;
  pendingKeys: Set<string>;
  apiUnavailable: boolean;
  loadForGrid: (grid: NwsGrid) => void;
  loadForSpots: (spots: SpotFeature[]) => void;
}

export function useWind(): WindHookState {
  const [forecasts, setForecasts] = useState<Record<string, GridForecast>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [pendingKeys, setPendingKeys] = useState<Set<string>>(new Set());

  const mountedRef = useRef(true);
  const inFlightKeysRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const loadForGrid = useCallback((grid: NwsGrid) => {
    const key = gridKey(grid);
    const cached = getCachedGridForecast(grid);
    if (cached) {
      setForecasts((prev) => (prev[key] ? prev : { ...prev, [key]: cached }));
      setErrors((prev) => {
        if (!(key in prev)) return prev;
        const next = { ...prev };
        delete next[key];
        return next;
      });
      return;
    }

    if (inFlightKeysRef.current.has(key)) return;
    inFlightKeysRef.current.add(key);

    setPendingKeys((prev) => {
      const next = new Set(prev);
      next.add(key);
      return next;
    });
    setErrors((prev) => {
      if (!(key in prev)) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });

    void fetchGridForecast(grid)
      .then((forecast) => {
        if (!mountedRef.current) return;
        setForecasts((prev) => ({ ...prev, [key]: forecast }));
      })
      .catch((err: unknown) => {
        if (!mountedRef.current) return;
        const msg =
          err instanceof Error ? err.message : "NWS wind request failed";
        setErrors((prev) => ({ ...prev, [key]: msg }));
      })
      .finally(() => {
        inFlightKeysRef.current.delete(key);
        if (!mountedRef.current) return;
        setPendingKeys((prev) => {
          if (!prev.has(key)) return prev;
          const next = new Set(prev);
          next.delete(key);
          return next;
        });
      });
  }, []);

  const loadForSpots = useCallback(
    (spots: SpotFeature[]) => {
      const seen = new Set<string>();
      for (const spot of spots) {
        if (spot.properties.tier === "nofly") continue;
        const grid = spot.properties.nwsGrid;
        const key = gridKey(grid);
        if (seen.has(key)) continue;
        seen.add(key);
        loadForGrid(grid);
      }
    },
    [loadForGrid],
  );

  const loadedCount = Object.keys(forecasts).length;
  const errorCount = Object.keys(errors).length;
  const apiUnavailable =
    loadedCount === 0 && errorCount > 0 && pendingKeys.size === 0;

  return {
    forecasts,
    errors,
    pendingKeys,
    apiUnavailable,
    loadForGrid,
    loadForSpots,
  };
}
