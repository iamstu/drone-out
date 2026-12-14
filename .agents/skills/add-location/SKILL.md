---
name: add-location
description: Adding a new city or metropolitan area to Drone Out across both the Python data pipeline and the React city switcher.
---

# Add Location Skill

Use this skill when adding a new city to Drone Out (for example, Denver, Austin, Seattle, or Leander). Because Overture PMTiles cover the globe and NOAA/NWS wind covers the entire US, adding a new US city requires **zero backend changes** and only a few declarative config updates.

## Step 1: Gather City Parameters
Before editing code, determine:
- **`slug` / `id_prefix`:** Short lowercase identifier (e.g., `"denver"`, `"austin"`).
- **`name` / `state` / `display_name`:** Must match Overture's `divisions/division_area` `names.primary` value (e.g., `"Denver"`, `"CO"`, `"Denver, CO"`).
- **`bbox_wgs84`:** `(min_lon, min_lat, max_lon, max_lat)` enclosing the target metro area. Important: `fetch_overture.py` clips the division polygon to this bbox so offshore enclaves (like SF's Farallon Islands) do not bloat the working area. For sprawling metros (e.g., Austin at 724 km^2), clip to a core-metro sub-bbox (~15x20 km, targeting ~150-280 spots so `spots.geojson` stays under ~450 KB and NWS grid lookups stay fast). You can probe Overture `divisions/division_area` in DuckDB first to check `names.primary`, bbox, and area in km^2.
- **`metric_crs`:** Exact UTM zone EPSG code in meters (`EPSG:326{zone}` for Northern Hemisphere, where `zone = floor((lon + 180) / 6) + 1`, e.g., `EPSG:32613` for CO, `EPSG:32610` for SF, `EPSG:32614` for Austin/Leander).
- **`center` & `default_zoom`:** Map center `[lon, lat]` and zoom (`~11.5-12.2`).
- **`working_area_buffer_m`:** `1500.0` for standalone cities; `500.0` for dense coastal/metro borders.
- **`fallback_elev_m`:** Approximate mean city elevation (meters) for outlying club fields outside the clipped DEM.
- **Local drone ordinances:** Check city/county/park rules (e.g., municipal Natural Areas, State Parks, National Park Service units) and add `natural_area_ban_note` if applicable.

## Step 2: Register the City in the Pipeline
1. Add a `CityConfig` entry to `CITIES` in `pipeline/droneout/config.py`.
2. If the city has distinct protected-land naming that requires a hard-no (e.g., municipal preserves or regional park districts), update `_is_banned_protected()` in `pipeline/droneout/score.py` and add a matching unit test in `pipeline/tests/test_score.py`.

## Step 3: Run the Data Pipeline for the New City
From `drone-out/` (requires network access for Overture S3, FAA ArcGIS, USGS 3DEP, and NWS `/points`):
```bash
make data CITY=<slug>
```
This isolates raw/work caches under `pipeline/data/raw/<slug>/` and `pipeline/data/work/<slug>/`, and exports static files to:
- `web/public/data/<slug>/spots.geojson`
- `web/public/data/<slug>/overlays.geojson`
- `web/public/data/<slug>/meta.json`
- `web/public/data/cities.json` (updated manifest)

If you resize `bbox_wgs84` after an initial run, delete `pipeline/data/work/<slug>/droneout.ddb` and re-run `fetch_overture`, `fetch_faa`, and `fetch_dem` with `--force` (keeping `pipeline/data/raw/<slug>/nws_grid_cache.json` to avoid re-fetching NWS gridpoints).

## Step 4: Audit Spot Quality (Never Skip)
Inspect the generated `web/public/data/<slug>/spots.geojson` and DuckDB tables:
- Check tier balance (`great`, `ok`, `poor`, `nofly`) and file size (keep `spots.geojson` well under 500 KB).
- Inspect distinct `(name, class)` rows in DuckDB's `protected` table against `_is_banned_protected()` in `score.py` (catches Overture misclassifications such as State Parks tagged `national_park`).
- Verify zero non-club spots fall outside DEM bounds (`slopeDeg == 0.0` combined with unusually large `clearRadiusM` can indicate edge-crossing polygons).
- Verify FAA LAANC ceiling distribution, stadium rings, and FAA recreational club fields.
- Review the top 15 flyable spots and 15 no-fly spots for real-data quirks (private pastures, miscategorized POIs, missing local bans, clipped boundaries, or unexpected 0-row tables), and spot-check 5-10 top locations on satellite imagery.

## Step 5: Wire the City into the Web Frontend
1. In `web/src/lib/cities.ts`:
   - Add `"<slug>"` to the `CitySlug` union type.
   - Add the `CityConfig` object to `CITIES` (matching `center` and `defaultZoom` from `config.py`).
   - `CityDropdown`, `url.ts` (`#city=<slug>`), `useUrlState`, `useSpots`, `MapView`, and `AboutPanel` pick it up automatically.
2. Update `web/src/lib/cities.test.ts` to assert the new slug is validated and resolved.
3. Update supported-city lists, UTM examples, and test/spot counts in `README.md`, `AGENTS.md`, and `Makefile` (`help` target).

## Step 6: Verify & Ship
```bash
make lint test build
make coverage
```
Confirm 0 errors, 0 warnings, clean local preview in `make dev` (switching to the new city and clicking a spot to confirm live NWS wind), then commit, push, and run `make zip` if packaging a submission.
