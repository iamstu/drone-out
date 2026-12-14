# AGENTS.md — Drone Out

Read `PLAN.md` for full architecture, scoring math, and milestone scope.

## Project Overview
**Drone Out** is a static web app for recreational drone pilots (**Fort Collins, CO**, **San Francisco, CA**, and **Austin, TX**, extensible via `config.py` / `cities.ts`). An offline Python pipeline (`pipeline/`) pulls **Overture Maps (`2026-11-18.0`)**, FAA airspace/facility maps, and USGS 3DEP 10 m elevation data to compute launch spots, clear radii, scores, and plain-language explanations. A static React + TypeScript + MapLibre app (`web/`) displays them and fetches live wind directly from the NOAA/NWS API (`api.weather.gov`).

There is **no backend and no database**.

## Directory Map
- `PLAN.md` — Authoritative design & milestone spec.
- `pipeline/droneout/` — Offline data prep (`uv`-managed Python 3.12+, DuckDB, Shapely ≥ 2.1, GeoPandas, Rasterio, Pydantic v2).
- `pipeline/tests/` — Pytest unit and synthetic geometry tests.
- `web/src/` — Vite + React + TypeScript (strict) + MapLibre GL JS + PMTiles.
- `web/public/data/` — Per-city pipeline outputs (`{foco,sf,austin}/{spots,overlays}.geojson`, `meta.json`) and `cities.json`.
- `docs/validation.md` — Manual 20-spot satellite-imagery validation log.
- `.agents/skills/` — Domain and workflow skills (`overture-pipeline`, `maplibre-frontend`, `build-and-verify`, `launch-local`, `add-location`). Load the relevant skill before making non-trivial edits or running operational tasks.

## Non-Negotiable Invariants
1. **Pinned Overture release:** Always use `OVERTURE_RELEASE = "2026-11-18.0"` from `pipeline/droneout/config.py`.
2. **Exact spatial intersection, never bbox-only:** Overture contains dateline-spanning polygons (e.g., Papahānaumokuākea) and giant BLM polygons that match every bbox query. Always apply `ST_Intersects` against the buffered city working area polygon (clipped to `CITY_BBOX_WGS84`) after bbox pre-filtering.
3. **Metric CRS for all geometry math:** Project to each city's metric UTM CRS (`ACTIVE_CITY.metric_crs`, e.g., `EPSG:32613` for Fort Collins, `EPSG:32610` for San Francisco, `EPSG:32614` for Austin) for buffers, areas, distances, and `maximum_inscribed_circle`. Reproject to `EPSG:4326` only on export.
4. **Honest safety & data wording:**
   - Never claim a flight is "legal." Report suitability and known restrictions only; always include a "check local rules" / B4UFLY note.
   - Missing data ≠ clear. Flag estimated building heights (`bldgHEstimated`) and under-mapped tree zones.
   - Hard-no spots are **never hidden**; render them greyed out with the exact disqualifying reason.
5. **Single source of truth for types & config:**
   - All tunable buffers, weights, and thresholds live in `pipeline/droneout/config.py`.
   - Output GeoJSON schema lives in `pipeline/droneout/schema.py` and generates `web/src/types/spot.ts` via `make schema`.
6. **Attribution required:** Preserve Overture/OSM (ODbL), FAA, USGS 3DEP, and NOAA/NWS attribution in the UI.

## Coding Standards (Enforced by ESLint, Ruff, and Code Review)
1. **Control flow & function size:**
   - **No `switch` statements** — use typed `Record` / dict lookup maps.
   - **No `if` statements nested more than 1 level deep** and **no nested ternaries** — flatten with early returns, guard clauses, or lookup tables.
   - Keep imperative functions small (~10 lines where practical) and files readable (~100–200 lines), without splitting into multi-nested helper chains just to game line counts. Declarative object/JSX/style builders may be longer when flat.
2. **Avoid mutation & awkward state plumbing:**
   - Prefer pure declarative composition over imperative mutation (e.g., pass full MapLibre `StyleSpecification` layers at mount instead of calling `map.addSource` / `map.addLayer`).
   - Model exclusive async states as a single discriminated union (e.g., `loading | ready | error`) instead of parallel maps/sets that require `delete` / manual synchronization.
   - Never mutate `ref.current` during React render; sync refs inside `useEffect`.
   - Avoid pass-through parameters, boolean-flag parameters, dead exports, and unused default args.
3. **Naming & single source of truth for literals:**
   - Use **`camelCase`** for all TypeScript variables, object keys, and CSS module class names (except external wire/API contracts such as MapLibre style keys, NWS payloads, and `overrides.json`), and **`snake_case`** for Python variables, parameters, and internal fields.
   - Use **descriptive full words** that clearly communicate what a value holds and how it is used — avoid single-letter variables (`p`, `s`, `f`, `h`, `d`, `g`, `r`, `o`, `e`) and cryptic abbreviations (`con`, `ctx`, `buf`, `src`, `dst`, `loc`, `dist`, `opts`, `res`, `feat`, `prev`, `cls`, `cat`, `kw`).
   - **ASCII-only source files:** Never put raw non-ASCII characters (en/em dashes, curly quotes, ellipsis, middle dots, raw Unicode glyphs) in `.ts`, `.tsx`, `.css`, or `.py` files. Use plain ASCII for prose/punctuation (`-`, `"`, `...`, `|`, `~`, `Sec.`) and numeric hex entities (`&#x2197;`, `&#x2713;`) or HTML4 entities (`&deg;`, `&larr;`) or `\uXXXX` escapes when a UI icon glyph is needed (avoid HTML5-only named entities like `&nearr;` which JSX does not decode).
   - Never duplicate hex colors, URLs, attribution strings, MapLibre layer/source IDs, or magic numbers:
     - Frontend CSS colors live in `web/src/styles/tokens.css`; TS colors, URLs, timing, and map IDs live in `web/src/lib/constants.ts`.
     - Pipeline constants, buffers, thresholds, and log format live in `pipeline/droneout/config.py`.
4. **Type safety & external data boundaries:**
   - **Explicit return types everywhere:** Every TypeScript function/component (`@typescript-eslint/explicit-function-return-type`) and every Python function (`ANN2` + `ANN001`) must declare an explicit return type.
   - **No `!` non-null assertions** and **no `as unknown as` double casts** in TypeScript; use runtime type guards (`isGeoJsonSource`, `isTierFilter`, `isGridForecast`) and proper generics.
   - Validate untrusted JSON (e.g., `sessionStorage`) before narrowing.
   - In Python, type DuckDB connections as `duckdb.DuckDBPyConnection`, use frozen Pydantic `BaseModel`s or `NamedTuple`s instead of untyped `dict[str, Any]` / positional tuples, and serialize/deserialize via `model_dump_json()` / `model_validate_json()`.
5. **Resource management, networking & security:**
   - Always open DuckDB connections with `with connect(...) as connection:` and dynamic file sets with `contextlib.ExitStack()`.
   - Parameterize SQL values with `?` and validate dynamic SQL table identifiers (`_SAFE_IDENT_RE`).
   - Run independent browser fetches in parallel (`Promise.all`) and cancel in-flight fetches on unmount with `AbortController`.
6. **React & UI discipline:**
   - Reserve `useEffect` for synchronizing with external systems (WebGL map, DOM `<dialog>`, network fetches, `window` events, timers); derive dependent values during render instead of chaining `useEffect` + `setState`.
   - Group wide component prop lists into cohesive slices (`search`, `wind`, `location`) and keep each component's CSS module co-located.
   - Use native `<dialog>` (`showModal()`) for modals so focus trapping, focus restoration, and `Escape` work accessibly out of the box.
   - Never use array index keys (`key={i}`) when a stable identifier or text key exists.
7. **Comments & tests:**
   - Keep comments brief (1-2 lines) explaining *why*, source origin, or interface usage - never restating obvious code.
   - Every exported non-UI function (hooks, `lib/`, `map/` helpers, and public pipeline helpers) must have unit tests covering every branch/path it can take.
   - Do not modify test files to hide failures; if a refactor improves a function signature covered by tests, flag the signature change explicitly.

## Common Commands
- `make setup` — Install Python and JS dependencies.
- `make test` — Run `pytest` and `vitest`.
- `make coverage` — Run `pytest` (`pytest-cov`) and `vitest` (`@vitest/coverage-v8`) with branch coverage reports.
- `make lint` — Run `ruff check`, `eslint`, and `tsc --noEmit`.
- `make format` — Format Python and TypeScript.
- `make dev` — Start Vite dev server.
- `make data [CITY=foco|sf|austin]` — Run full offline pipeline for a city.
- `make schema` — Regenerate TS types from Pydantic schema.
- `make zip` — Create clean submission `.zip` and Ashby-ready `.pdf` from `git HEAD`.
