# Drone Out: Implementation Plan

> Target city: **Fort Collins, CO**. Overture release: **`2026-11-18.0`**, kept fixed so results can be reproduced.
> This document replaces `drone-out-plan.md`, which holds the background research and city comparison.
> Status: **planning**, last updated 2026-12-09.

---

## 1. Product

### 1.1 Pitch
**Drone Out shows recreational drone pilots in Fort Collins where they can launch nearby: open, flat, clear of obstacles, within FAA rules, and flyable in today's wind. Every rating comes with a plain explanation.**

### 1.2 Target user
A hobby pilot with a small consumer drone (DJI Mini/Air class), on a phone, deciding where to go fly in the next hour or this weekend. They have passed the FAA's TRUST test but don't know airspace maps or local park rules well.

### 1.3 What the user wants to know
| # | Question | How the app answers |
|---|---|---|
| 1 | Where's a good spot near me? | Map and list of spots, ranked by score and distance |
| 2 | Is it within the rules? | FAA altitude limit, "LAANC needed" badge, natural-area ban, stadium-event warning, "check local rules" link |
| 3 | Is it safe to fly *right now*? | Live wind and gusts for the user's drone class, 6-hour strip, cold and rain warnings |
| 4 | **Why** is it rated this way? | Plain-language reasons per spot, e.g. "Open grass 120 m across · Power line 70 m N · Tallest building nearby 9 m" |
| 5 | What's it like when I get there? | Ground surface, slope, nearest amenities (restroom, water, parking), directions link *(stretch: nearby cafés, restaurants, hobby shops from Overture Places)* |

### 1.4 Not goals (v1)
- Telling anyone a flight is *legal*. The app reports suitability and known restrictions only.
- Commercial (Part 107) pilots, waivers, night operations.
- Accounts, community ratings, user-submitted spots.
- Cities other than Fort Collins for v1 — shipping one city keeps the static bundle small (≤ 2 MB GeoJSON), lets us hand-validate 20 spots against satellite imagery, and lets us verify real municipal rules (like FoCo's Natural Area ban). The pipeline is parameterized in `config.py` so adding another US city (e.g. Leander) is a stretch goal, not a rewrite.

---

## 2. Success criteria

| Area | Bar |
|---|---|
| Product sense | Top-rated spots look like genuinely good launch sites when checked against satellite imagery (≥ 17 of 20 sampled). Greyed-out spots each have a correct, specific reason. |
| UX | Someone new finds a flyable spot and understands why it was picked within 30 s on a phone, without instructions. |
| Engineering | No live backend. Loads fast on 4G (data on first load ≤ 2 MB, app usable < 3 s). If the wind API fails, the app shows that clearly instead of breaking. Data prep reruns from scratch with one command. |
| Judgment | The README explains every cut and every place the data is weak. The UI never presents missing data as "clear." |

---

## 3. Architecture

```mermaid
flowchart LR
  subgraph Pipeline["pipeline/ (Python, run offline)"]
    A["fetch_overture<br/>DuckDB to S3 GeoParquet"] --> D["candidates<br/>dissolve, subtract obstacles,<br/>find launch point"]
    B["fetch_faa<br/>ArcGIS altitude-limit grids, stadiums,<br/>flying sites"] --> E["features"]
    C["fetch_dem<br/>USGS 3DEP 1/3 arc-second<br/>(partial read over HTTP)"] --> E
    D --> E --> F["score + reasons"] --> G["export"]
    H["fetch_basemap<br/>pmtiles extract of Overture tiles"] --> G
  end
  G --> J["web/public/data/<br/>spots.geojson · overlays.geojson ·<br/>basemap.pmtiles · meta.json"]
  J --> W["web/ (Vite + React + TS + MapLibre)"]
  N["api.weather.gov<br/>(live, from browser, open to all sites)"] --> W
  W --> X["Static host"]
```

**Main decisions**
1. **No backend or database.** Everything except wind is computed ahead of time into static files. *Why:* free hosting, always up, fast. Overture publishes monthly, so keeping data fresh only requires a **scheduled monthly GitHub Actions job** (stretch) that checks Overture's STAC catalog for a new release, reruns `make data`, and opens a PR / triggers a static redeploy — still zero live backend.
2. **Wind fetched live in the browser.** The NWS API allows browser calls from any site (verified). The data prep stores each spot's NWS forecast grid cell, so the browser skips the extra lookup.
3. **Overture's own map tiles as the base map.** We cut Fort Collins out of Overture's published world tile files (`pmtiles extract`) and host the result ourselves. *Why:* no API key, shows Overture again, works offline-ish.
4. **Data prep in Python, app in TypeScript.** Each language is used for what it's best at. The interface between them is a typed GeoJSON format (§6).
5. **All distance math in meters.** Geometry is projected to EPSG:32613 (UTM zone 13N) for buffers and distances, and exported back to WGS84.

---

## 4. Repository layout

```
drone-out/
├── PLAN.md                     ← this file
├── README.md                   ← submission README (written last)
├── drone-out-plan.md           ← research notes / city comparison
├── Makefile                    ← `make data`, `make dev`, `make test`, `make build`
├── pipeline/
│   ├── pyproject.toml          ← uv-managed; duckdb, geopandas, shapely>=2.1, pyproj, rasterio, numpy, httpx, pydantic, pytest, ruff
│   ├── droneout/
│   │   ├── config.py           ← release, city, area box, buffers, weights, thresholds (one place for every tunable value)
│   │   ├── fetch_overture.py
│   │   ├── fetch_faa.py
│   │   ├── fetch_dem.py
│   │   ├── fetch_basemap.py
│   │   ├── candidates.py
│   │   ├── features.py
│   │   ├── score.py
│   │   ├── reasons.py
│   │   ├── nws_grid.py         ← spot → NWS forecast grid cell lookup (run once, cached)
│   │   ├── export.py
│   │   └── schema.py           ← pydantic models for the output format; also emits JSON Schema
│   ├── tests/
│   └── data/                   ← gitignored: raw/ (downloads), work/ (DuckDB, intermediates)
├── web/
│   ├── package.json            ← vite, react, typescript (strict), maplibre-gl, pmtiles, vitest, eslint, prettier
│   ├── public/data/            ← pipeline output (committed if total ≤ ~30 MB, see §11)
│   └── src/
│       ├── main.tsx, App.tsx
│       ├── types/spot.ts       ← generated from pipeline JSON Schema (json-schema-to-typescript)
│       ├── map/                ← MapView.tsx, basemapStyle.ts, layers.ts
│       ├── components/         ← TopBar, DroneClassToggle, SpotList, SpotSheet, ReasonList, WindStrip, Legend, LayerToggle, AboutPanel, Onboarding
│       ├── lib/                ← wind.ts (NWS fetch + parsing), flyability.ts, distance.ts, url.ts
│       ├── hooks/              ← useSpots, useWind, useGeolocation, useUrlState
│       └── styles/             ← CSS Modules
└── docs/
    ├── validation.md           ← manual spot review results + screenshots
    └── screenshots/
```

---

## 5. Data prep in detail

All steps are repeatable and cache their downloads in `pipeline/data/raw/`. `make data` runs the full sequence. Each step can also run on its own (`uv run python -m droneout.<step>`).

### 5.1 Area
- **City boundary:** Overture `divisions/division_area`, subtype `locality`, name `Fort Collins` (147.8 km²; box `-105.157,40.473,-104.982,40.639`). Verified present.
- **Working area** = city boundary plus a 1.5 km buffer, so parks just outside the edge and nearby hazards are included.
- **FAA recreational flying sites** are fetched within 20 km and shown as a separate "Club field" category.

### 5.2 `fetch_overture.py`
Uses DuckDB `read_parquet` on `s3://overturemaps-us-west-2/release/2026-11-18.0/...`. It does a quick bounding-box pre-filter, then **an exact overlap test against the working area**. That exact test is required because of the dateline-spanning Papahānaumokuākea polygon and huge BLM shapes (see §10).

| Table | Overture source | Filter |
|---|---|---|
| `candidates_raw` | `base/land_use` | class ∈ {park, pitch, grass (subtype managed), recreation_ground, meadow} |
| `avoid_areas` | `base/land_use` | subtype ∈ {residential, education, medical, military, religious, cemetery}; class ∈ {playground, dog_park, golf_course, driving_range, stadium} |
| `protected` | `base/land_use` | subtype `protected` |
| `buildings` | `buildings/building` | all; keep `height`, `num_floors`, footprint |
| `trees` | `base/land` | subtype tree (points and tree_row lines), forest, wood areas |
| `power` | `base/infrastructure` | subtype power (lines, cables, towers, poles, substations), communication |
| `helipads` | `base/infrastructure` | class helipad |
| `amenities` | `base/infrastructure` | class ∈ {toilets, drinking_water, parking} |
| `water` | `base/water` | all areas; streams, canals and ditches as lines |
| `roads` | `transportation/segment` | subtype road and rail, with class |
| `places_sensitive` | `places/place` | Hard-no & sensitive POIs (verified in FoCo): `government_office`, `government_department`, `courthouse`, `religious_organization`, `museum`, `monument`, `jail_or_prison`, `military_site`, `military_base`, `police_station`, `fire_station`, `zoo`, `public_utility`, `water_utility_provider`, `electric_utility_provider`, `natural_gas_utility_provider`, `elementary_school`, `middle_school`, `high_school`, `hospital`, plus any place with `memorial`, `monument`, or `cemetery` in `taxonomy.primary` or `names.primary` |
| `park_names` | `places/place` | basic_category park, to name unnamed land-use areas |

### 5.3 `fetch_faa.py`
ArcGIS services under `services6.arcgis.com/ssFJjBXIUyZDrSYZ` (verified):
- `FAA_UAS_FacilityMap_Data` → altitude-limit grid squares (`CEILING`, `APT1_NAME`). FoCo: 130 grids from Northern Colorado Regional (0/100/200/400 ft).
- `Stadiums` → Canvas Stadium. Drones are banned within 3 NM during major events, from 1 h before to 1 h after. This is a **warning, not a hard no**, since we have no event schedule.
- `Recreational_Flyer_Fixed_Sites` → FoCo FPV McConnell Raceway (Laporte), Rocky Mountain Modeleers (Wellington).
- `Part_Time_National_Security_UAS_Flight_Restrictions`, `Prohibited_Areas`, `National_Defense_Airspace_TFR_Areas` → none in FoCo today. Still fetched, so rerunning catches new ones.
- Saved as GeoJSON with the download date. `meta.json` records it ("FAA data as of …").

### 5.4 `fetch_dem.py`
- Source: USGS 3DEP 1/3 arc-second, tile `n41w105`, a "cloud-optimized" file that supports partial reads: `https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/n41w105/USGS_13_n41w105.tif`. The file is 345 MB, but range requests are supported (verified), so `rasterio` reads **only the working-area window** over HTTP.
- Reproject to UTM 13N at 10 m. Compute slope in degrees with numpy gradients. Keep elevation and slope arrays in `data/work/`.
- Sample per spot: slope at the launch point, **90th-percentile slope inside the clear circle**, and elevation.

### 5.5 `candidates.py`: the main spatial step
1. **Dissolve** overlapping and adjacent candidate areas (a pitch inside a park becomes one area), then split back into connected pieces.
2. **Name** each area from the containing `land_use` park name, else the nearest `places` park within 50 m, else "Unnamed open space near {nearest road}."
3. **Remove the avoid areas** (golf, dog parks, playgrounds, stadiums, K-12 school grounds, residential, cemeteries, hospitals). Rationale for each is in §5.8.
4. **Remove buffered obstacles** (meters, all in `config.py`):

   | Obstacle | Buffer |
   |---|---|
   | Building footprint | 10 m |
   | Tree point / tree row | 6 m |
   | Forest/wood area | 5 m |
   | Power line, minor line, cable | 25 m |
   | Power tower/pole | 10 m |
   | Communication / mobile phone tower | 50 m |
   | Motorway, trunk, primary, secondary roads; rail | 30 m |
   | Tertiary, residential, service, unclassified roads | 10 m |
   | Footway, path, cycleway | 3 m |
   | Water area / stream / canal / ditch | 5 m |

5. **Launch point** = center of the **largest circle that fits in the remaining open space** (`shapely.maximum_inscribed_circle`, shapely ≥ 2.1). The circle's radius is the **clear radius**. Large areas (> 4 ha remaining) may yield up to 3 launch points spread out (repeat after removing a 2× radius around each found point), so big parks aren't collapsed into one spot.
6. **Drop** pieces with clear radius < 12 m. They're kept in a debug layer to show what was removed and why.
7. Output: `spots_geom` (launch point, clear circle, open-area polygon, original area id, name).

### 5.6 `features.py`
Per launch point (distance math in UTM):

| Feature | Definition |
|---|---|
| `clear_radius_m` | from 5.5 |
| `open_area_m2` | remaining open area of the parent piece |
| `max_bldg_h_100m`, `bldg_h_estimated` | tallest building within 100 m. Missing heights are estimated: `num_floors × 3.2 m` if known, else footprint < 250 m² → 5 m, < 1,000 m² → 8 m, else 12 m. Flagged as estimated. |
| `n_trees_50m` | tree points within 50 m, plus a tree-row/forest length/area equivalent |
| `dist_power_line_m`, `dist_tower_m` | nearest power line; nearest tower/pole/comm tower |
| `near_sensitive` | list of {residential, school, hospital} within 50 m of the clear circle |
| `surface` | from `land_use.surface` if present, else inferred from class (pitch → "grass (assumed)", etc.), else `unknown` |
| `faa_ceiling_ft` | limit of the grid square containing the point; `null` = no grid (uncontrolled, 400 ft) |
| `laanc_required` | `faa_ceiling_ft != null` |
| `stadium_event_nm` | distance to Canvas Stadium in NM; `≤ 3.0 NM` warns of 3 NM event TFR (1 h before–1 h after major events); `3.0–3.5 NM` warns of proximity to the boundary (0.5 NM VLOS buffer — don't fly toward the stadium on game days) |
| `helipad_dist_m` | nearest helipad; warning if < 1,000 m |
| `protected_area` | name and class if the point falls inside a protected area |
| `slope_deg`, `slope_p90_deg`, `elev_m` | from DEM |
| `amenities` | nearest toilet, drinking water and parking with distances (≤ 800 m) |
| `data_quality` | share of nearby buildings with real heights; tree-mapping density within 300 m vs the city median (flags "trees may be under-mapped here") |
| `nws_grid` | `{office, x, y}` from `nws_grid.py` (deduplicated by rounding coordinates to 0.01°) |

### 5.7 `score.py`
**Hard no.** The spot is still shown, greyed out, with the reason:

| Rule | Source | Reason text |
|---|---|---|
| FAA altitude limit = 0 ft | FAA | "FAA limit is 0 ft here (near Northern Colorado Regional). No recreational flights." |
| Inside a City Natural Area or County Open Space | Overture `protected` + name match ("Natural Area", "Open Space") | "Inside {name}. Fort Collins bans drones in Natural Areas (Muni Code §23-193)." |
| Inside a national-security, prohibited or defense restriction | FAA | "{name}: federal no-drone zone." |
| Cemetery, religious center, museum, monument, or memorial (of any kind) | Overture `land_use` (`cemetery`, `grave_yard`, `religious`) + `places` (`religious_organization`, `museum`, `monument`, or `memorial`/`monument`/`cemetery` in name/taxonomy) within 50 m | "No-fly zone: {name} ({category}). Respectful/sensitive site." |
| Government office, courthouse, police/fire station, prison, military site, zoo, or critical utility | Overture `land_use` (`military`) + `places` (`government_office`, `government_department`, `courthouse`, `police_station`, `fire_station`, `jail_or_prison`, `military_site`, `military_base`, `zoo`, utility providers) + `infrastructure` (`substation`, `plant`) within 50–100 m | "No-fly zone: near {name} ({category}). Restricted/sensitive facility." |
| `slope_p90_deg` > 10° | DEM | "Ground too steep to launch (≈{n}°)." |

**Score (0–100)** = Σ weightᵢ × subscoreᵢ, with each subscore between 0 and 1 and the weights in `config.py`:

| Factor | Weight | Subscore (clamped 0–1) |
|---|---|---|
| Open space | 30 | (clear_radius − 12) / (60 − 12) |
| Trees | 15 | 1 − n_trees_50m / 25 |
| Power lines / towers | 15 | min( (dist_line − 25)/(150 − 25), (dist_tower − 10)/(80 − 10) ) |
| Nearby buildings | 10 | 1 − (max_bldg_h_100m − 8) / (30 − 8) |
| People & privacy | 10 | 1.0 none · 0.5 residential · 0.2 school/hospital |
| Airspace | 10 | no grid 1.0 · 400 ft 0.9 · 200 ft 0.6 · 100 ft 0.3 |
| Slope | 5 | 1 − (slope_p90 − 2) / (10 − 2) |
| Surface | 5 | grass/dirt/compacted 1.0 · unknown 0.8 · paved 0.7 · gravel/sand 0.5 |

**Tiers:** ≥ 75 **Great**, 50–74 **OK**, < 50 **Poor**, or **No-fly** (hard no). **Warnings** don't change the score but always show on the spot card: LAANC needed, stadium events, helipad nearby, estimated heights, possibly under-mapped trees, protected area that isn't a confirmed ban.

Weights are a judgment call, not a model. They're shown openly in the About panel, and tuning against the validation sample (M7) is recorded in `docs/validation.md`.

### 5.8 Judgment calls (repeat in README)
| Decision | Reason |
|---|---|
| Exclude golf courses and driving ranges | Private land, people and balls in the air |
| Exclude dog parks | Dogs chase drones; people stand in close groups |
| Exclude playgrounds (+15 m) | Children; flying over people |
| Exclude K-12 school grounds | Not public during school hours; privacy |
| Hard-no on cemeteries, religious centers, museums, monuments, and memorials of any kind | Privacy, respect, and common site-level bans; enforced via Overture `land_use` + `places` (50 m buffer) + name/taxonomy match |
| Hard-no on government offices, courthouses, police/fire stations, prisons, military sites, zoos, and utility/power facilities | Security, emergency operations, wildlife, and critical-infrastructure rules; enforced via Overture `places` + `infrastructure` (50–100 m buffer) |
| Natural Areas = hard no | Explicit city code ban; Overture tags these areas |
| Stadium = warning only | The ban applies only during events, and we have no schedule |
| Missing building height = estimate + flag | 42% of FoCo buildings have no height; dropping them would understate obstacles |
| Never show "legal" | Local park rules aren't fully knowable from data |

### 5.9 `reasons.py`
Builds an ordered list of `{kind: "good" | "warn" | "bad", text}` per spot: the strongest positives, the main negatives, then warnings. It's deterministic and unit-tested, and limited to about 6 items. The UI shows them as written, so all wording lives in Python and tests catch wording mistakes.

### 5.10 `fetch_basemap.py`
`pmtiles extract` from `https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/2026-11-18.0/{base,buildings,transportation}.pmtiles` (verified to exist; ~130–190 GB global files; extract reads only the needed parts) with the working-area box, max zoom 15. Target **≤ 25 MB total**; if it's bigger, drop buildings below zoom 14 or merge the files with `tile-join`.

### 5.11 `export.py`
- `spots.geojson`: launch points with all properties (§6). Expected ≈ 400–900 features, ≤ 1 MB.
- `overlays.geojson`: FAA grids, natural-area outlines, stadium 3 NM ring, flying sites (~100 KB).
- `obstacles.pmtiles` (optional layer, via tippecanoe): power lines/towers, tree points, buildings coloured by height. Loaded only when the layer is turned on.
- `meta.json`: Overture release, FAA download date, DEM source, pipeline git SHA, generation time, weights.
- Validated against `schema.py` before writing; the build **fails** on schema errors or if any required source returned zero features.

---

## 6. Data format (`spots.geojson`)

```ts
// web/src/types/spot.ts — generated from pipeline/droneout/schema.py
type Tier = "great" | "ok" | "poor" | "nofly";
interface Reason { kind: "good" | "warn" | "bad"; text: string }

interface SpotProps {
  id: string;                    // stable: hash of parent Overture land_use id(s) + launch index
  name: string;
  kind: "park" | "club_field";
  tier: Tier;
  score: number | null;          // null when nofly
  subscores: Record<"open"|"trees"|"power"|"buildings"|"people"|"airspace"|"slope"|"surface", number>;
  reasons: Reason[];
  warnings: string[];
  clearRadiusM: number;
  maxBldgH100m: number; bldgHEstimated: boolean;
  nTrees50m: number;
  distPowerLineM: number | null; distTowerM: number | null;
  surface: string;
  faaCeilingFt: number | null; laancRequired: boolean;
  stadiumEventNm: number | null;
  slopeDeg: number; slopeP90Deg: number; elevM: number;
  amenities: { toilet?: number; water?: number; parking?: number }; // meters
  nwsGrid: { office: string; x: number; y: number };
  sourceIds: string[];           // Overture GERS ids of parent land_use features
}
```

---

## 7. Web app

### 7.1 Screens and layout
- **Desktop:** map on the right, list on the left (sorted by score, or by distance once the user's location is known), spot details in the sidebar.
- **Mobile (main target):** full-screen map. A **bottom sheet** peeks to show the top 3 spots, drags up for the full list, and opens a spot's details. Top bar with drone-class toggle and "Flyable now."

### 7.2 Components
| Component | What it does |
|---|---|
| `TopBar` | App name, `DroneClassToggle` (Mini <250 g / Standard), **Flyable now** toggle, locate-me button |
| `MapView` | MapLibre with the Overture base map; spots layer (circles colored by tier, with **icons as well as color** for color-blind users); clear-circle outline for the selected spot; optional layers |
| `Legend` | Tier key and "grey = no-fly (tap for why)" |
| `LayerToggle` | Obstacles, FAA altitude limits, Natural Areas, Club fields |
| `SpotList` | Ranked list; each row: name, tier badge, score, distance, wind chip if loaded |
| `SpotSheet` | Name, tier and score, **ReasonList**, warnings, key numbers (clear radius, tallest building, trees, power, slope, surface, FAA limit / LAANC), **WindStrip**, amenities, "Directions" (Apple/Google Maps link), "Copy link" |
| `WindStrip` | Next 6 hours: sustained and gust in mph, a chip colored by drone class, plus temperature and rain chance |
| `AboutPanel` | How scoring works (weights table), data sources and dates, attribution, disclaimer, B4UFLY link |
| `Onboarding` | Three-line first-visit card ("Green = good launch spot · Tap for why · Toggle 'Flyable now' for live wind"); dismissed state saved in `localStorage` |

### 7.3 Live wind (`lib/wind.ts`, `lib/flyability.ts`)
- **Endpoint:** `GET https://api.weather.gov/gridpoints/{office}/{x},{y}`. FoCo center = `BOU/63,100` (verified). Responses are time series like `"2026-12-09T18:00:00+00:00/PT1H"` with speeds in km/h, so parsing must expand each time span into hours and convert to mph.
- **When it's fetched:** when a spot opens, or for the **unique grid cells of the visible spots** when "Flyable now" is on. At most 4 requests at once. Results are cached in memory and `sessionStorage` for 15 minutes.
- **Drone-class limits** (in config, shown in About):

  | Class | Good | Marginal | No-fly |
  |---|---|---|---|
  | Mini (< 250 g) | gust < 15 mph | 15–20 | > 20 |
  | Standard (250–900 g) | gust < 18 mph | 18–24 | > 24 |

  Extra warnings: rain chance ≥ 50%, temperature ≤ 32 °F ("cold reduces battery life," relevant in Fort Collins winters).
- **Failure:** on timeout or error, the strip shows "Wind unavailable — check a forecast before flying." Static scores still work, and "Flyable now" is disabled with a tooltip.

### 7.4 URL state
`#spot={id}&class=mini&now=1&z=…&c=…`, so links can be shared and the back button works.

### 7.5 Accessibility and performance
- Tiers shown by color **plus** icon and text label; contrast AA; the list works with a keyboard; ARIA labels on map controls.
- First load: app JS (≤ 250 KB gzipped incl. MapLibre code-split if possible) + `spots.geojson` (≤ 1 MB). Base-map tiles stream on demand. Lighthouse mobile performance ≥ 85.

---

## 8. Testing and validation

| Layer | Tests |
|---|---|
| Data-prep units (pytest) | Subscore math at boundaries; each hard-no rule; tier cutoffs; reason text for fixed inputs; building-height estimates |
| Geometry (pytest, small made-up shapes) | Square park with a building in one corner → launch point in the opposite area, expected clear radius ± 1 m; power line across a park splits it; dateline-spanning polygon is excluded by the exact overlap test |
| Format | Exported GeoJSON validates against the JSON Schema; TypeScript types regenerate with no diff (checked automatically) |
| Web units (vitest) | NWS time-span parsing and km/h→mph; flyability tiers per class; distance sort; URL state round-trip |
| Smoke test (Playwright, stretch) | Load app → open a spot → sheet shows reasons; mocked NWS failure shows the fallback |
| **Manual check** | 20 spots (10 top, 5 middle, 5 no-fly) checked against satellite imagery; results, mistakes and tuning recorded in `docs/validation.md` with screenshots |
| Sanity checks | FAA club fields appear; Spring Canyon / Rolland Moore / Edora parks get reasonable scores; no spot lies inside a Natural Area unless marked no-fly |

Lint and format: `ruff` (Python), `eslint` + `prettier` (TS), TypeScript `strict`. A short GitHub Actions workflow runs `make test` (optional, cheap).

---

## 9. Milestones

Each milestone ends in a working state and a commit.

| # | Milestone | Done when | Est. | Status |
|---|---|---|---|
| M0 | **Scaffold** | git init; `pipeline/` uv project; `web/` Vite React TS app; Makefile; lint and format; `.gitignore` | 1 h | Done |
| M1 | **Fetch** | `make fetch` builds raw tables for all sources §5.2–5.4 with exact overlap filtering; counts logged; reruns use the cache | 3 h | Done |
| M2 | **Candidates and launch points** | `candidates.py` outputs launch points + clear circles; geometry tests pass; quick visual check in geojson.io / QGIS looks right | 4 h | Done |
| M3 | **Features, score, reasons** | All §5.6 features; hard-no rules; scores; reasons; unit tests; `spots.geojson` passes the schema | 4 h | Done |
| M4 | **App skeleton** | Overture base map from local PMTiles; spots layer by tier; tap → SpotSheet with reasons; list view | 4 h | Done |
| M5 | **Wind** | NWS fetch with caching; WindStrip; drone-class toggle; "Flyable now" filter; failure state | 3 h | Done |
| M6 | **Polish** | Mobile bottom sheet; onboarding; About panel with weights and attribution; layer toggles; URL state; accessibility pass; Lighthouse | 4 h | Done |
| M7 | **Validate and tune** | 20-spot check done; weights/buffers tuned; `docs/validation.md` written | 2 h | Done |
| M8 | **Ship** | Deployed; range requests confirmed on host; README; repo zip; submission form | 2 h | In Progress (ready to deploy) |
| | | **Total (rough)** | **≈ 27 h** | |

**Stretch, in priority order (only after M8 quality is solid):**
1. Nearby post-flight spots (cafés, restaurants, hobby shops) on the spot card using Overture `places` already pulled for the city (filtered strictly to `confidence >= 0.85` and `operating_status = 'open'`).
2. "Best time to fly today": scan the hourly forecast for the calmest window per spot.
3. Monthly GitHub Actions cron workflow to check Overture's STAC catalog for a new release, rerun `make data`, and open a PR / trigger a static redeploy.
4. "Report a spot issue" button (pre-filled GitHub Issue with spot ID + coords) backed by `pipeline/overrides.json` so confirmed ground-truth reports (locked gate, local sign, new construction) can flip a spot to `nofly` or attach a verified note with zero backend.
5. Wind-direction × terrain exposure (ridge/valley shape vs wind direction) from the original notes.
6. Playwright smoke test and automated checks on every push.
7. A second city to show the data prep works elsewhere (e.g. Leander, where all airspace is uncontrolled).
8. Full community ratings / thumbs up-down (v2, only once there is user volume to justify a backend DB, auth, and moderation).

---

## 10. Data risks and how they're handled

| Problem (found while checking) | How it's handled |
|---|---|
| Papahānaumokuākea polygon has a −180…180 bounding box, so it matches every area query | Exact overlap test against the working area after the bounding-box pre-filter (§5.2); unit test |
| "BLM – Royal Gorge Field Office" (260k ha) pulled in by its bounding box | Same exact test; and only *named* Natural Area / Open Space protected areas are hard no |
| 42% of FoCo buildings have no height | Estimate + `bldgHEstimated` flag + "estimated" label in UI |
| Tree and power-line coverage depends on how well volunteers mapped each area (missing ≠ clear) | `data_quality` tree-density check vs city median → "trees may be under-mapped here" warning |
| Fort Collins *city park* drone policy unclear in sources (Natural Areas clearly banned) | Treat parks as allowed with a "check local rules" note; **verify on fcgov.com before shipping**; if restricted, add a "City park: permission may be required" warning |
| Larimer County Open Space drone policy unverified | Verify; until then mark hard no to be safe and say so |
| FAA data changes (altitude limits, temporary restrictions) | Show "FAA data as of {date}"; always link B4UFLY; no promise of temporary-restriction coverage |
| Overture category errors (e.g. ATM tagged `cafe` in SF) | Candidates come from `land_use` (OSM-derived, more reliable for parks), not Places categories |

---

## 11. Hosting and delivery

- **Host:** Render Static Site (static Vite build, free tier, no cold-start sleep). **Check in M8:** Overture S3 PMTiles stream cleanly in production. **Fallback:** put extracted Fort Collins `.pmtiles` on Cloudflare R2 (free tier, public bucket) and keep the app on Render.
- **Data in git:** commit `web/public/data/` if the total ≤ ~30 MB, so reviewers can `npm run dev` without running the data prep. Otherwise commit `spots.geojson` / `overlays.geojson` / `meta.json` and document `make basemap` for the PMTiles.
- **Attribution (required):** "© OpenStreetMap contributors (ODbL) · Overture Maps Foundation · FAA · USGS 3DEP · NOAA/NWS", shown on the map and in About.
- **Submission:** deployed URL + zip of the repo (with `pipeline/`, the README, and no `pipeline/data/raw`).

---

## 12. README outline (per brief)
1. **Pitch** (one sentence) + screenshot/GIF + live URL
2. **Why this idea:** a real hobby; existing apps (B4UFLY, Aloft) answer "is it legal" but not "is it a *good* launch spot"
3. **How it works:** data-prep diagram, scoring table, what Overture provides vs. outside sources
4. **Key trade-offs:** static vs. backend; one city; weights as openly stated judgment; estimated heights
5. **Cuts and why:** community ratings, terrain-wind modeling, 1 m elevation data, popularity, local park rules
6. **Data limits found:** dateline polygon, coverage gaps, Places miscategorization, why "missing ≠ clear"
7. **Validation:** link to `docs/validation.md`
8. **Run it:** `make data`, `make dev`, `make test`; prerequisites (uv, node, tippecanoe, pmtiles)
9. **What I'd do next**

---

## 13. Open questions
- [ ] Confirm Fort Collins city-park drone policy (fcgov.com Parks rules) → affects warnings, not architecture.
- [ ] Confirm Larimer County Open Space drone policy.
- [ ] Hosting: Vercel range-request support for PMTiles (check in M8).
- [ ] Final name: "Drone Out"?
