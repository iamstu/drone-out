import { useEffect, useState } from "react";
import type { FeatureCollection } from "geojson";
import { DEFAULT_CITY_SLUG, type CitySlug } from "../lib/cities";
import { URLS } from "../lib/constants";
import type { SpotFeature, SpotFeatureCollection } from "../types/spot";

/** Pipeline build metadata loaded from /data/<city>/meta.json; shown in AboutPanel & list header. */
export interface DataMeta {
  city: string;
  overtureRelease: string; // Pinned Overture release tag used during offline data prep
  faaFetchedAtUtc: string | null; // ISO timestamp of last FAA ArcGIS fetch
  demSource: string;
  demTiles: string[]; // USGS 1x1 deg DEM tiles mosaicked for this city
  generatedAtUtc: string;
  gitSha: string;
  scoreWeights: Record<string, number>; // Factor weights (sum=100) from pipeline config.py
  tierCutoffs: { great: number; ok: number };
  totalSpots: number;
  countsByTier: Record<string, number>;
}

/** Static datasets loaded per city from /data/<city>/*. */
interface SpotsState {
  spots: SpotFeature[]; // Parsed launch spot features from spots.geojson
  overlays: FeatureCollection | null; // FAA grids, protected areas, stadium ring from overlays.geojson
  meta: DataMeta | null;
  tilesBaseUrl: string | null; // Local /data/tiles for default dev city if extracted, else public Overture S3 PMTiles
  loading: boolean;
  error: string | null;
}

const INITIAL_STATE: SpotsState = {
  spots: [],
  overlays: null,
  meta: null,
  tilesBaseUrl: null,
  loading: true,
  error: null,
};

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(`Failed to load ${url} (${response.status})`);
  }
  return (await response.json()) as T;
}

async function detectLocalTilesBase(
  base: string,
  citySlug: CitySlug,
  signal: AbortSignal,
): Promise<string | null> {
  // Local PMTiles extract only covers the default dev city; stream other cities & prod from S3
  if (!import.meta.env.DEV || citySlug !== DEFAULT_CITY_SLUG) return null;
  const localBase = `${window.location.origin}${base}data/tiles`;
  try {
    const response = await fetch(`${localBase}/base.pmtiles`, {
      method: "HEAD",
      signal,
    });
    const contentType = response.headers.get("content-type") ?? "";
    // Vite dev server returns text/html (index.html fallback) for missing files
    return response.ok && !contentType.includes("text/html") ? localBase : null;
  } catch {
    return null;
  }
}

export function useSpots(citySlug: CitySlug = DEFAULT_CITY_SLUG): SpotsState {
  const [state, setState] = useState<SpotsState>(INITIAL_STATE);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const base = import.meta.env.BASE_URL;
    const cityBase = `${base}data/${citySlug}`;

    Promise.all([
      fetchJson<SpotFeatureCollection>(`${cityBase}/spots.geojson`, signal),
      fetchJson<FeatureCollection>(`${cityBase}/overlays.geojson`, signal),
      fetchJson<DataMeta>(`${cityBase}/meta.json`, signal),
      detectLocalTilesBase(base, citySlug, signal),
    ])
      .then(([spotsCollection, overlays, meta, localTilesBase]) => {
        if (signal.aborted) return;
        const tilesBaseUrl =
          localTilesBase ?? `${URLS.overtureTilesRoot}/${meta.overtureRelease}`;
        setState({
          spots: spotsCollection.features,
          overlays,
          meta,
          tilesBaseUrl,
          loading: false,
          error: null,
        });
      })
      .catch((caughtError: unknown) => {
        if (signal.aborted) return;
        const errorMessage =
          caughtError instanceof Error
            ? caughtError.message
            : "Failed to load map data";
        setState((previous) => ({
          ...previous,
          loading: false,
          error: errorMessage,
        }));
      });

    return (): void => controller.abort();
  }, [citySlug]);

  return state;
}
