---
name: maplibre-frontend
description: Working on the React + TypeScript + MapLibre GL JS static frontend in web/ for Drone Out.
---

# MapLibre Frontend Skill

Use this skill when building or modifying UI components, map layers, wind fetching, or state in `web/`.

## Stack & Conventions
- Vite + React + TypeScript (`strict: true`), MapLibre GL JS, `pmtiles`, Vitest, ESLint, Prettier, CSS Modules.
- Run from `web/`: `npm run dev`, `npm test -- --run`, `npm run lint`, `npm run typecheck`, `npm run build`.
- Data types in `src/types/spot.ts` are generated from `pipeline/droneout/schema.py` via `make schema`. Do not hand-edit generated types.

## Map & PMTiles
- Register the PMTiles protocol once before creating the MapLibre map (`new pmtiles.Protocol()` + `maplibregl.addProtocol("pmtiles", protocol.tile)`), and compose all basemap, obstacle, overlay, and spot layers declaratively in the initial `StyleSpecification` (avoid imperative `map.addSource` / `map.addLayer`).
- Place `NavigationControl` and compact `AttributionControl` at `"top-right"`, collapse the attribution toggle on map load, and hide `.maplibregl-ctrl-compass` on desktop (`>=768px`) via `global.css`.
- Load static city data from `${import.meta.env.BASE_URL}data/${citySlug}/...` so subpath deployments and city switching work cleanly. Gate local `/data/tiles/base.pmtiles` probing to `import.meta.env.DEV && citySlug === DEFAULT_CITY_SLUG` so production and additional cities stream directly from Overture S3 with zero 404 probe.
- Render spot tiers with **both color and icon/symbol** (never color alone) to keep the map accessible.
- Hard-no (`nofly`) spots stay visible (greyed out) and clickable so users can read why a spot is disqualified.
- Show the selected spot's `clearRadiusM` circle on the map.

## Live Wind (NOAA/NWS)
- Fetch `https://api.weather.gov/gridpoints/{office}/{x},{y}` directly from the browser (CORS is enabled; do not try to set a custom `User-Agent` header in `fetch`).
- NWS values use ISO-8601 duration intervals (e.g. `2026-12-09T18:00:00+00:00/PT2H`) and speeds in `km/h`. Expand intervals into hourly slots and convert `km/h -> mph` (`* 0.621371`).
- Deduplicate requests by unique `{office, x, y}`, limit concurrency to ≤ 4, and cache in memory + `sessionStorage` for 15 minutes.
- Degrade gracefully on error/timeout: show "Wind unavailable — check a forecast before flying", keep static scores usable, and disable "Flyable now" with a clear message.

## UX & Safety Copy
- Mobile-first: full-screen map with an overlaid collapsible bottom sheet (`peek` / `half` / `full`) and compact 3-row `TopBar` (`CityDropdown`, custom rating popover dropdown); desktop uses a left sidebar + right map.
- Never use the word "legal" to describe a spot. Always show FAA data date, attribution (OSM/ODbL, Overture, FAA, USGS, NWS), and a B4UFLY / local-rules note.
- Sync active city, selected spot, tier filter, drone class, and "Flyable now" to URL hash state (`#city=...&spot=...&class=...&now=...&filter=...`).
