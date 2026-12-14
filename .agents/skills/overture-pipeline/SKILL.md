---
name: overture-pipeline
description: Working on the Python/DuckDB/Shapely offline geospatial pipeline in pipeline/droneout/ for Drone Out.
---

# Overture Geospatial Pipeline Skill

Use this skill when modifying or adding modules in `pipeline/droneout/` or tests in `pipeline/tests/`.

## Stack & Conventions
- Managed with `uv` (`cd pipeline && uv run ...`). Python 3.12+.
- Formatting/linting: `uv run ruff check .` and `uv run ruff format .`.
- All tunable constants (release version, CRS, buffers, weights, thresholds, URLs) live in `droneout/config.py`. Do not hardcode magic numbers in pipeline stages.
- Every pipeline step must be idempotent, cache raw downloads under `pipeline/data/raw/` (or `raw/<slug>/` for non-default cities via `DRONEOUT_CITY`), write intermediate artifacts to `pipeline/data/work/` (or `work/<slug>/`), and fail loudly if an upstream source returns 0 features.

## DuckDB + Overture Rules
- Always set `SET geometry_always_xy = true;` and `SET s3_region = 'us-west-2';`.
- Overture GeoParquet path: `s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}/theme={theme}/type={type}/*` with `hive_partitioning=1`.
- **Two-stage spatial filter:** Clip the city division polygon to `CITY_BBOX_WGS84` via `ST_Intersection` (preventing offshore enclaves such as SF's Farallon Islands from bloating the extent), then filter on `bbox.xmin / xmax / ymin / ymax` for Parquet row-group pruning followed by `ST_Intersects(geometry, working_area_geom)` to exclude dateline-spanning or oversized polygons (e.g., Papahānaumokuākea, BLM Royal Gorge).
- When joining DuckDB `ST_Read` GeoJSON layers (CRS `EPSG:4326`) with Overture geometries (`OGC:CRS84`), align CRS explicitly with `ST_SetCRS(geom, 'OGC:CRS84')`.

## Geometry & Scoring Rules
- Project all geometries to the active city's metric UTM CRS (`METRIC_CRS` from `ACTIVE_CITY.metric_crs`, e.g., `EPSG:32613` for Fort Collins, `EPSG:32610` for San Francisco, `EPSG:32614` for Austin) before buffering, differencing, area calculation, or `shapely.maximum_inscribed_circle`. Clip `candidates_raw` to `working_area` via `ST_Intersection` so edge-crossing parks never produce launch points outside the fetched obstacle/DEM extent.
- Reproject back to `EPSG:4326` only at export time (`export.py`).
- Keep `score.py` and `reasons.py` pure (no I/O, no spatial library calls) so they are fast and easy to unit-test with frozen Pydantic `BaseModel`s / dataclasses (`SpotFeatures`, `HardNoSite`, `ScoreResult`).
- Missing building heights (e.g., ~42% in Fort Collins) must be estimated using `num_floors * 3.2` or footprint area buckets and flagged with `bldg_h_estimated = True`.
- Validate exported `web/public/data/<city>/spots.geojson` against `droneout/schema.py` before writing, and run `make schema` whenever `schema.py` changes.
