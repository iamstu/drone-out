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
- Every pipeline step must be idempotent, cache raw downloads under `pipeline/data/raw/`, write intermediate artifacts to `pipeline/data/work/`, and fail loudly if an upstream source returns 0 features.

## DuckDB + Overture Rules
- Always set `SET geometry_always_xy = true;` and `SET s3_region = 'us-west-2';`.
- Overture GeoParquet path: `s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}/theme={theme}/type={type}/*` with `hive_partitioning=1`.
- **Two-stage spatial filter:** First filter on `bbox.xmin / xmax / ymin / ymax` for Parquet row-group pruning, then filter with `ST_Intersects(geometry, working_area_geom)` to exclude dateline-spanning or oversized polygons (e.g., Papahānaumokuākea, BLM Royal Gorge).
- When joining DuckDB `ST_Read` GeoJSON layers (CRS `EPSG:4326`) with Overture geometries (`OGC:CRS84`), align CRS explicitly with `ST_SetCRS(geom, 'OGC:CRS84')`.

## Geometry & Scoring Rules
- Project all geometries to `EPSG:32613` (UTM Zone 13N, meters) before buffering, differencing, area calculation, or `shapely.maximum_inscribed_circle`.
- Reproject back to `EPSG:4326` only at export time (`export.py`).
- Keep `score.py` and `reasons.py` pure (no I/O, no spatial library calls) so they are fast and easy to unit-test with plain Python dicts/dataclasses.
- Missing building heights (~42% in Fort Collins) must be estimated using `num_floors * 3.2` or footprint area buckets and flagged with `bldg_h_estimated = True`.
- Validate exported `spots.geojson` against `droneout/schema.py` before writing, and run `make schema` whenever `schema.py` changes.
