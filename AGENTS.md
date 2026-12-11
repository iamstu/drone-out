# AGENTS.md — Drone Out

Read `PLAN.md` for full architecture, scoring math, and milestone scope.

## Project Overview
**Drone Out** is a static web app for recreational drone pilots in **Fort Collins, CO**. An offline Python pipeline (`pipeline/`) pulls **Overture Maps (`2026-11-18.0`)**, FAA airspace/facility maps, and USGS 3DEP 10 m elevation data to compute launch spots, clear radii, scores, and plain-language explanations. A static React + TypeScript + MapLibre app (`web/`) displays them and fetches live wind directly from the NOAA/NWS API (`api.weather.gov`).

There is **no backend and no database**.

## Directory Map
- `PLAN.md` — Authoritative design & milestone spec.
- `pipeline/droneout/` — Offline data prep (`uv`-managed Python 3.12+, DuckDB, Shapely ≥ 2.1, GeoPandas, Rasterio, Pydantic v2).
- `pipeline/tests/` — Pytest unit and synthetic geometry tests.
- `web/src/` — Vite + React + TypeScript (strict) + MapLibre GL JS + PMTiles.
- `web/public/data/` — Pipeline output (`spots.geojson`, `overlays.geojson`, `basemap.pmtiles`, `meta.json`).
- `docs/validation.md` — Manual 20-spot satellite-imagery validation log.
- `.agents/skills/` — Domain skills (`overture-pipeline`, `maplibre-frontend`). Load the relevant skill before making non-trivial edits.

## Non-Negotiable Invariants
1. **Pinned Overture release:** Always use `OVERTURE_RELEASE = "2026-11-18.0"` from `pipeline/droneout/config.py`.
2. **Exact spatial intersection, never bbox-only:** Overture contains dateline-spanning polygons (e.g., Papahānaumokuākea) and giant BLM polygons that match every bbox query. Always apply `ST_Intersects` against the buffered Fort Collins working area polygon after bbox pre-filtering.
3. **Metric CRS for all geometry math:** Project to `EPSG:32613` (UTM Zone 13N) for buffers, areas, distances, and `maximum_inscribed_circle`. Reproject to `EPSG:4326` only on export.
4. **Honest safety & data wording:**
   - Never claim a flight is "legal." Report suitability and known restrictions only; always include a "check local rules" / B4UFLY note.
   - Missing data ≠ clear. Flag estimated building heights (`bldgHEstimated`) and under-mapped tree zones.
   - Hard-no spots are **never hidden**; render them greyed out with the exact disqualifying reason.
5. **Single source of truth for types & config:**
   - All tunable buffers, weights, and thresholds live in `pipeline/droneout/config.py`.
   - Output GeoJSON schema lives in `pipeline/droneout/schema.py` and generates `web/src/types/spot.ts` via `make schema`.
6. **Attribution required:** Preserve Overture/OSM (ODbL), FAA, USGS 3DEP, and NOAA/NWS attribution in the UI.

## Common Commands
- `make setup` — Install Python and JS dependencies.
- `make test` — Run `pytest` and `vitest`.
- `make lint` — Run `ruff check`, `eslint`, and `tsc --noEmit`.
- `make format` — Format Python and TypeScript.
- `make dev` — Start Vite dev server.
- `make data` — Run full offline pipeline.
- `make schema` — Regenerate TS types from Pydantic schema.
