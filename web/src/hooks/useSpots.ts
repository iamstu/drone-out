import { useEffect, useState } from "react";
import type { FeatureCollection } from "geojson";
import type { SpotFeature, SpotFeatureCollection } from "../types/spot";

/** Pipeline build metadata loaded from /data/meta.json; shown in AboutPanel & list header. */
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

/** Static datasets loaded once at app startup from /data/*. */
export interface SpotsState {
  spots: SpotFeature[]; // Parsed launch spot features from spots.geojson
  spotsGeoJson: SpotFeatureCollection | null;
  overlays: FeatureCollection | null; // FAA grids, protected areas, stadium ring from overlays.geojson
  meta: DataMeta | null;
  tilesBaseUrl: string | null; // Local /data/tiles if extracted, else public Overture S3 PMTiles
  loading: boolean;
  error: string | null;
}

const REMOTE_OVERTURE_TILES_BASE =
  "https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/2026-11-18.0";

async function resolveTilesBaseUrl(base: string): Promise<string> {
  const localBase = `${window.location.origin}${base}data/tiles`;
  try {
    const resp = await fetch(`${localBase}/base.pmtiles`, { method: "HEAD" });
    const ct = resp.headers.get("content-type") ?? "";
    // Vite dev server returns text/html (index.html fallback) for missing files
    if (resp.ok && !ct.includes("text/html")) {
      return localBase;
    }
  } catch {
    // Fall back to public Overture S3 PMTiles
  }
  return REMOTE_OVERTURE_TILES_BASE;
}

export function useSpots(): SpotsState {
  const [state, setState] = useState<SpotsState>({
    spots: [],
    spotsGeoJson: null,
    overlays: null,
    meta: null,
    tilesBaseUrl: null,
    loading: true,
    error: null,
  });

  useEffect(() => {
    let cancelled = false;
    const base = import.meta.env.BASE_URL;

    async function load() {
      try {
        const [spotsResp, overlaysResp, metaResp, tilesBaseUrl] =
          await Promise.all([
            fetch(`${base}data/spots.geojson`),
            fetch(`${base}data/overlays.geojson`),
            fetch(`${base}data/meta.json`),
            resolveTilesBaseUrl(base),
          ]);

        if (!spotsResp.ok) {
          throw new Error(`Failed to load spots.geojson (${spotsResp.status})`);
        }
        if (!overlaysResp.ok) {
          throw new Error(
            `Failed to load overlays.geojson (${overlaysResp.status})`,
          );
        }
        if (!metaResp.ok) {
          throw new Error(`Failed to load meta.json (${metaResp.status})`);
        }

        const [spotsGeoJson, overlays, meta] = (await Promise.all([
          spotsResp.json(),
          overlaysResp.json(),
          metaResp.json(),
        ])) as [SpotFeatureCollection, FeatureCollection, DataMeta];

        if (cancelled) return;
        setState({
          spots: spotsGeoJson.features,
          spotsGeoJson,
          overlays,
          meta,
          tilesBaseUrl,
          loading: false,
          error: null,
        });
      } catch (err) {
        if (cancelled) return;
        setState((prev) => ({
          ...prev,
          loading: false,
          error: err instanceof Error ? err.message : "Failed to load map data",
        }));
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  return state;
}
