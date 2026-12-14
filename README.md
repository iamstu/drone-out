# Drone Out

**Drone Out shows recreational drone pilots where they can launch nearby — open, flat, clear of obstacles, within known FAA & local rules, and flyable in today's wind — with a plain-language explanation for every rating.**

> **Live app:** https://drone-out.onrender.com
> **Supported cities:** Fort Collins, CO (`172` spots) · San Francisco, CA (`159` spots) · Austin, TX (`253` spots) · **Overture Maps release:** `2026-11-18.0` (pinned)

---

## Why This Idea

Existing drone apps (FAA B4UFLY, Aloft) answer *"Is the airspace restricted?"*, not *"Where is an actual open, flat spot I can safely take off without hitting trees, power lines, or crowds?"*.

Overture Maps is uniquely well-suited for that second question because it unifies **six themes in one open schema** — parks and protected land (`base/land_use`), building footprints and heights (`buildings`), mapped trees (`base/land`), power lines, towers, restrooms, water, and parking (`base/infrastructure`), roads (`transportation`), and sensitive POIs like schools, hospitals, churches, cemeteries, museums, and government offices (`places`). Combining those layers via metric-CRS spatial subtraction and `shapely.maximum_inscribed_circle` yields concrete launch points, clear radii, and human-readable reasons.

**Why Fort Collins + San Francisco + Austin?** Before writing code, I probed San Francisco, Leander TX, and Fort Collins CO against Overture and FAA data, then expanded to central Austin via the parameterized city pipeline:
- **Fort Collins, CO (default):** Rich Overture coverage, a clean gradient of FAA LAANC ceilings (`0 / 100 / 200 / 400 ft`) around Northern Colorado Regional Airport, a 3 NM stadium event zone (Canvas Stadium), 3 official FAA recreational club fields, foothill terrain slope, and a municipal Natural Area drone ban (Muni Code §23-193) enforced directly from Overture's `protected` layer.
- **San Francisco, CA (built-in city switcher):** Demonstrates the exact same parameterized pipeline on a completely different metro — coastal hills where USGS 3DEP slope filters out steep parks (Bernal Heights, Billy Goat Hill, Alta Plaza), National Park Service bans (GGNRA / Alcatraz / Maritime NHP), SFO/OAK LAANC ceilings, Oracle Park's 3 NM event ring, `SF Drone School - GAA Fields` FAA club site, and clear urban launch spaces like Moscone Rec Center, John McLaren Park, and Golden Gate Park.
- **Austin, TX (built-in city switcher):** Central Austin (`253` spots) featuring a full 6-step FAA Class C/D LAANC ceiling gradient (`0 / 50 / 100 / 200 / 300 / 400 ft`) around Austin-Bergstrom Intl (KAUS) and Austin Executive (KEDC), DKR-Texas Memorial Stadium's 3 NM event zone (plus Circuit of the Americas), 3 FAA recreational club fields (Lester Field, Mary Moore Searight, Old Settlers Park), Balcones Escarpment slope filtering, Texas State Park enforcement (McKinney Falls State Park), and local nature preserves (Blunn Creek, Big Walnut Creek, Blair Woods).
- **Leander, TX (skipped for v1):** No controlled airspace (every spot is 400 ft uncontrolled) and sparse OSM tree mapping.

---

## How It Works

```
pipeline/ (Python, offline)
  Overture GeoParquet (DuckDB S3) ──┐
  FAA ArcGIS (LAANC, stadiums, RC) ─┼─► Metric-CRS spatial subtraction (per-city UTM)
  USGS 3DEP 10 m DEM (HTTP range) ──┤   + maximum_inscribed_circle launch discovery
  NWS /points grid lookup (cached) ─┘   + pure scoring & plain-language reasons
                                              │
                                              ▼
                       web/public/data/{foco,sf,austin}/ (~345–460 KB/city)
                       spots.geojson · overlays.geojson · meta.json · cities.json
                                              │
                                              ▼
web/ (Static React + TypeScript + MapLibre GL JS)
  Overture PMTiles basemap + live browser wind from api.weather.gov
```

### What Overture Provides vs. Outside Sources
| Layer | Source | Role |
|---|---|---|
| Candidate parks, pitches, rec grounds & adjacent lawns | **Overture** `base/land_use` | Candidate areas + exact launch-point surface |
| Protected Natural Areas, Open Spaces, State Parks | **Overture** `base/land_use` | Hard-no enforcement & map boundaries |
| Buildings & heights (~58% populated; rest estimated) | **Overture** `buildings` | 10 m exclusion buffer + tallest-building-within-100 m metric |
| Trees & wooded areas | **Overture** `base/land` | 5–6 m exclusion buffer + tree density + under-mapped warning |
| Power lines, towers, comm towers, substations, amenities | **Overture** `base/infrastructure` | 10–50 m exclusion buffers, critical-utility hard-no, restrooms/water/parking |
| Roads, rail, trails, water | **Overture** `transportation` & `base/water` | 3–30 m exclusion buffers + fallback area naming |
| Sensitive & nearby POIs | **Overture** `places` | 50–100 m hard-no buffers (cemeteries, memorials, churches, museums, gov/emergency/prisons/zoos), privacy penalties, and up to 3 nearest open cafés/restaurants/breweries/hobby shops (`<=600 m`, `confidence >= 0.85`) |
| Vector basemap + toggleable Obstacles layer | **Overture** PMTiles | Daylight basemap + height-colored buildings, power lines, trees |
| Airspace ceilings, stadium TFR, RC club fields | FAA UAS Data Delivery System | `0–400 ft` LAANC grids, stadium 3/3.5 NM warnings (Canvas Stadium, Oracle Park, DKR-Texas Memorial Stadium), club fields |
| Terrain slope & elevation | USGS 3DEP 1/3 arc-second (~10 m) | `>10°` launch-slope hard-no & flatness subscore |
| Live 12-hour wind, gusts, temp & rain | NOAA / NWS (`api.weather.gov`) | Client-side flyability for Mini (`<15/20 mph`) & Standard (`<18/24 mph`), 6-hour strip, and **Best daylight window (12h)** |
| Maintainer spot overrides | `pipeline/overrides.json` | Offline override file applied during export to flip a verified spot to `nofly` or attach a warning note on the next build (pilot-facing reporting UI intentionally deferred) |

### Scoring Model (0–100, Transparent in UI)
Every weight lives in [pipeline/droneout/config.py](pipeline/droneout/config.py) and is displayed in the app's **About** modal:
- **Open clear radius (30%)** · **Trees `<50 m` (15%)** · **Power lines/towers (15%)** · **Building height `<100 m` (10%)** · **Privacy/sensitive neighbors (10%)** · **FAA airspace ceiling (10%)** · **Slope (5%)** · **Ground surface (5%)**.
- **Hard-no disqualifiers** are never hidden — they remain greyed-out and clickable with the exact reason (0 ft FAA ceiling, federal restrictions, National Park Service lands such as GGNRA / Presidio / Maritime NHP, Fort Collins Natural Areas / Open Spaces, State Parks, respectful/sensitive sites, government/emergency/critical-utility facilities, or launch slope `>10°`).

---

## Key Trade-Offs & Cuts

| Decision | Trade-off / Why |
|---|---|
| **Static pre-computed data, no backend** | Everything except live NWS wind runs offline into ~345–460 KB per city of static GeoJSON (`{city}/spots.geojson` + `{city}/overlays.geojson`). Gives zero-cost hosting, fast loads, and high reliability. Monthly Overture updates could run via a scheduled GitHub Action without adding a server. |
| **Curated multi-city bundles (Fort Collins + San Francisco + Austin)** | Keeps each city payload tiny, lets us validate outputs against satellite imagery and real local rules (Fort Collins Muni Code §23-193, SF National Park Service / GGNRA bans, Texas State Parks & Austin nature preserves), and proves the same parameterized pipeline works across different geographies. All city config lives in `config.py` and `cities.ts`. |
| **Overture PMTiles streamed in prod, local extract optional** | Fort Collins PMTiles total ~75 MB, so `web/public/data/tiles/` is gitignored. In local dev, `useSpots.ts` uses local tiles for the default city (`foco`) if `make basemap` was run; additional cities (`sf`, `austin`) and all production builds stream directly from Overture's public CORS-enabled S3 PMTiles with zero 404 probe. |
| **Cut: Community star/thumbs ratings & user issue reporting** | Requires auth, a database, moderation, and suffers from cold-start empty states. The offline pipeline supports checked-in maintainer overrides (`pipeline/overrides.json`), while a pilot-facing submission workflow is deferred until there is a lightweight intake backend. |
| **Cut: Terrain-wind amplification (TPI)** | Multiplying NWS wind direction by DEM ridge/valley exposure is unvalidated without anemometer ground truth; honest surface-wind gust limits with a 33 ft altitude-shear note are far more trustworthy. |
| **Cut: 1 m LiDAR DEM** | Much larger download with negligible impact on park-scale launch decisions compared to USGS 1/3 arc-second (~10 m) COG window reads. |
| **Never claim "legal"** | No national dataset captures every municipal park ordinance or temporary park signage. The app reports suitability and known restrictions only, and links FAA B4UFLY on every spot card. |

---

## Real Data Quirks Found & Fixed

Every one of these came from inspecting actual outputs rather than assuming clean data (see [docs/validation.md](docs/validation.md) for the full 20-spot audit):
1. **Dateline-spanning & oversized polygons:** Overture `land_use` contains Papahānaumokuākea Marine National Monument (`bbox -180..180`) and BLM Royal Gorge (`260k ha`), which match every bbox query. Solved with a two-stage filter: Parquet bbox pruning + exact `ST_Intersects` against the buffered city boundary.
2. **Fort Collins crosses the `-105°` meridian:** Reading a single USGS tile (`n41w105`) silently missed the western ~80% of Fort Collins and the foothills. `fetch_dem.py` dynamically resolves and mosaics all intersecting 1°×1° tiles (`n41w106` + `n41w105`).
3. **Private pastures & corporate lawns:** Initial candidate extraction included `agriculture/meadow` and standalone `managed/grass`, putting private fields at #1–#3. Restricting to public recreation cores (`park`, `pitch`, `recreation_ground` + directly adjacent lawns) raised named public spots from 46% to 74% (`172` spots: `61 great`, `60 ok`, `51 nofly`).
4. **Surface bleed across dissolved parks:** A tiny paved roller rink inside Spring Canyon Park overwrote the whole 45 ha grassy park as `recreation_paved`. Fixed by resolving `surface` at the exact launch coordinate.
5. **Overture `public_utility` noise:** In Fort Collins, `public_utility` is mostly dumpster-rental and junk-removal companies (`Skyline Roll Off Services`). Removed `public_utility` from hard-no places while keeping real power plants/substations from Overture `infrastructure`.
6. **Missing data ≠ clear:** ~42% of Fort Collins buildings lack `height` (estimated from floors/footprint and explicitly flagged `(est.)`), and >50% of outer spots have 0 mapped OSM trees within 300 m (capped at a cautious `0.6` tree subscore with an explicit UI warning instead of awarding `15/15`).

---

## Running Locally

**Prerequisites:** Python 3.12+ with [`uv`](https://docs.astral.sh/uv/), Node.js 20+, and optionally `pmtiles` (`brew install pmtiles`) for local offline basemap tiles.

```bash
# 1. Install Python pipeline and web dependencies
make setup

# 2. Start the web app (pre-generated Fort Collins, San Francisco & Austin data is committed in web/public/data/)
make dev
# -> http://localhost:5173

# 3. Run all tests (49 pytest + 72 vitest), branch coverage, and linters (ruff, eslint, tsc)
make lint test
make coverage

# 4. Re-run the full offline data pipeline for any configured city (`foco`, `sf`, or `austin`)
make data CITY=foco
make data CITY=sf
make data CITY=austin

# 5. (Optional) Extract local Fort Collins Overture PMTiles for offline dev
make basemap

# 6. Build clean submission archives from git HEAD (creates .zip + Ashby-ready .pdf copy)
make zip
```

Schema single source of truth: `pipeline/droneout/schema.py` generates `web/src/types/spot.ts` (including JSDoc field descriptions) via `make schema`.

---

## What I'd Do Next
1. **Monthly GitHub Actions refresh:** Poll Overture's STAC catalog monthly, rerun `make data` for each configured city, and open a PR for automatic static redeployment.
2. **Additional metros & tiled nationwide expansion:** Add more cities to `config.py` / `cities.ts` (or pack batch-processed metro outputs into `spots.pmtiles` on R2 for nationwide viewport streaming).
3. **Playwright E2E smoke test:** Automated browser verification of map render, city switching, spot selection, and mocked NWS fallback on every PR.
4. **Pilot spot-issue reporting workflow:** Add a lightweight submission intake (e.g. moderated form -> `pipeline/overrides.json` PR) so pilots can flag new "No Drones" signage, locked gates, or temporary construction.

### Longer-Term Ideas
- **Seasonal migratory bird & territorial wildlife advisories:** Integrate eBird / USFWS migratory flyway and seasonal nesting datasets to flag parks near ponds and wetlands during peak activity for aggressive or territorial species — notably Canada geese (a real hazard around Fort Collins parks like City Park and Sheldon Lake) and nesting raptors — surfacing seasonal warnings to protect both wildlife and drones.

---

## Attribution
© OpenStreetMap contributors (ODbL) · Overture Maps Foundation · FAA · USGS 3DEP · NOAA/NWS
