"""Fetch Overture Maps layers for the active city into DuckDB (Milestone M1).

Uses a two-stage spatial filter (Parquet bbox pruning + exact ST_Intersects against
the buffered city boundary) to exclude dateline-spanning and oversized polygons.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from typing import NamedTuple

import duckdb
import geopandas as gpd
from shapely import wkb

from droneout.config import (
    AMENITY_CLASSES,
    CITY_BBOX_WGS84,
    CITY_NAME,
    EXCLUDED_NEARBY_NAME_PATTERNS,
    EXPORT_CRS,
    HARD_NO_NAME_KEYWORDS,
    HARD_NO_PLACE_BUFFERS_M,
    LOG_FORMAT,
    METRIC_CRS,
    NEARBY_PLACE_CATEGORIES,
    NEARBY_PLACE_MIN_CONFIDENCE,
    OVERTURE_RELEASE,
    OVERTURE_S3_PREFIX,
    RAW_DIR,
    SOFT_SENSITIVE_PLACE_CATEGORIES,
    WORKING_AREA_BUFFER_M,
)
from droneout.db import connect, table_count, table_exists

log = logging.getLogger(__name__)

REQUIRED_TABLES = (
    "city_boundary",
    "working_area",
    "candidates_raw",
    "avoid_areas",
    "protected",
    "buildings",
    "trees",
    "power",
    "amenities",
    "water",
    "roads",
    "places_sensitive",
    "places_nearby",
    "park_names",
)
OPTIONAL_TABLES = ("helipads",)
ALL_TABLES = REQUIRED_TABLES + OPTIONAL_TABLES


class DirectTableSpec(NamedTuple):
    """Declarative Overture -> DuckDB direct-copy table definition."""

    table_name: str
    theme: str
    feature_type: str
    select_sql: str
    extra_where: str = ""


DIRECT_TABLE_SPECS: tuple[DirectTableSpec, ...] = (
    DirectTableSpec(
        table_name="buildings",
        theme="buildings",
        feature_type="building",
        select_sql="src.id, src.names.primary AS name, src.height, src.num_floors, src.geometry",
    ),
    DirectTableSpec(
        table_name="trees",
        theme="base",
        feature_type="land",
        select_sql="src.id, src.subtype, src.class, src.geometry",
        extra_where=(
            "src.subtype IN ('tree', 'forest') "
            "OR src.class IN ('wood', 'forest', 'tree', 'tree_row')"
        ),
    ),
    DirectTableSpec(
        table_name="water",
        theme="base",
        feature_type="water",
        select_sql="src.id, src.names.primary AS name, src.subtype, src.class, src.geometry",
    ),
    DirectTableSpec(
        table_name="roads",
        theme="transportation",
        feature_type="segment",
        select_sql="src.id, src.names.primary AS name, src.subtype, src.class, src.geometry",
        extra_where="src.subtype IN ('road', 'rail')",
    ),
)


def _sql_in(values: tuple[str, ...] | list[str]) -> str:
    escaped = [value.replace("'", "''") for value in values]
    return ", ".join(f"'{value}'" for value in escaped)


def build_working_area_wkt(city_wkb: bytes) -> tuple[str, tuple[float, float, float, float]]:
    """Buffer the city polygon in metric CRS and return (working_area_wkt, wgs84_bbox)."""
    city_geometry = wkb.loads(city_wkb)
    buffered_wgs84 = (
        gpd.GeoSeries([city_geometry], crs=EXPORT_CRS)
        .to_crs(METRIC_CRS)
        .buffer(WORKING_AREA_BUFFER_M)
        .to_crs(EXPORT_CRS)
        .iloc[0]
    )
    return buffered_wgs84.wkt, buffered_wgs84.bounds


def _stage_query(
    bbox: tuple[float, float, float, float],
    theme: str,
    feature_type: str,
    select_sql: str,
    extra_where: str = "",
) -> str:
    min_lon, min_lat, max_lon, max_lat = bbox
    where_extra = f" AND ({extra_where})" if extra_where else ""
    return f"""
    SELECT {select_sql}
    FROM read_parquet(
        '{OVERTURE_S3_PREFIX}/theme={theme}/type={feature_type}/*',
        hive_partitioning=1
    ) src, working_area wa
    WHERE src.bbox.xmin < {max_lon} AND src.bbox.xmax > {min_lon}
      AND src.bbox.ymin < {max_lat} AND src.bbox.ymax > {min_lat}
      AND ST_Intersects(src.geometry, wa.geometry)
      {where_extra}
    """


def _fetch_working_area(
    connection: duckdb.DuckDBPyConnection,
) -> tuple[float, float, float, float]:
    min_lon, min_lat, max_lon, max_lat = CITY_BBOX_WGS84
    log.info("Fetching %s city boundary from Overture %s...", CITY_NAME, OVERTURE_RELEASE)
    # Clip to CITY_BBOX_WGS84 so offshore enclaves (e.g. SF's Farallon Islands) don't bloat bbox
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE city_boundary AS
        SELECT
            id,
            names.primary AS name,
            ST_Intersection(
                geometry,
                ST_MakeEnvelope({min_lon}, {min_lat}, {max_lon}, {max_lat})
            ) AS geometry
        FROM read_parquet(
            '{OVERTURE_S3_PREFIX}/theme=divisions/type=division_area/*',
            hive_partitioning=1
        )
        WHERE bbox.xmin < {max_lon} AND bbox.xmax > {min_lon}
          AND bbox.ymin < {max_lat} AND bbox.ymax > {min_lat}
          AND subtype IN ('locality', 'county')
          AND names.primary = ?
        ORDER BY CASE WHEN subtype = 'locality' THEN 0 ELSE 1 END
        LIMIT 1
        """,
        [CITY_NAME],
    )
    if table_count(connection, "city_boundary") == 0:
        raise RuntimeError(f"City boundary for '{CITY_NAME}' not found in Overture divisions")

    city_wkb = bytes(
        connection.execute("SELECT ST_AsWKB(geometry) FROM city_boundary LIMIT 1").fetchall()[0][0]
    )
    working_area_wkt, working_area_bbox = build_working_area_wkt(city_wkb)
    connection.execute(
        "CREATE OR REPLACE TABLE working_area AS "
        "SELECT ST_SetCRS(ST_GeomFromText(?), 'OGC:CRS84') AS geometry",
        [working_area_wkt],
    )
    log.info("Working area buffered by %.0f m -> bbox %s", WORKING_AREA_BUFFER_M, working_area_bbox)
    return working_area_bbox


def _fetch_land_use(
    connection: duckdb.DuckDBPyConnection, bbox: tuple[float, float, float, float]
) -> None:
    log.info("Fetching base/land_use...")
    connection.execute(
        "CREATE OR REPLACE TEMP TABLE _stg_landuse AS "
        + _stage_query(
            bbox,
            "base",
            "land_use",
            "src.id, src.names.primary AS name, src.subtype, src.class, src.surface, src.geometry",
        )
    )
    connection.execute(
        """
        CREATE OR REPLACE TABLE candidates_raw AS
        SELECT * FROM _stg_landuse
        WHERE class IN ('park', 'pitch', 'recreation_ground', 'meadow')
           OR (class = 'grass' AND subtype = 'managed')
        """
    )
    connection.execute(
        """
        CREATE OR REPLACE TABLE avoid_areas AS
        SELECT * FROM _stg_landuse
        WHERE subtype IN (
            'residential', 'education', 'medical', 'military', 'religious', 'cemetery'
        )
           OR class IN (
            'playground', 'dog_park', 'golf_course', 'driving_range', 'stadium', 'grave_yard'
        )
        """
    )
    connection.execute(
        "CREATE OR REPLACE TABLE protected AS "
        "SELECT * FROM _stg_landuse WHERE subtype = 'protected'"
    )


def _fetch_infrastructure(
    connection: duckdb.DuckDBPyConnection, bbox: tuple[float, float, float, float]
) -> None:
    log.info("Fetching base/infrastructure...")
    amenity_sql = _sql_in(AMENITY_CLASSES)
    connection.execute(
        "CREATE OR REPLACE TEMP TABLE _stg_infra AS "
        + _stage_query(
            bbox,
            "base",
            "infrastructure",
            "src.id, src.names.primary AS name, src.subtype, src.class, src.height, src.geometry",
            f"src.subtype IN ('power', 'communication') OR src.class IN ('helipad', {amenity_sql})",
        )
    )
    connection.execute(
        "CREATE OR REPLACE TABLE power AS SELECT * FROM _stg_infra "
        "WHERE subtype IN ('power', 'communication')"
    )
    connection.execute(
        "CREATE OR REPLACE TABLE helipads AS SELECT * FROM _stg_infra WHERE class = 'helipad'"
    )
    connection.execute(
        f"CREATE OR REPLACE TABLE amenities AS SELECT * FROM _stg_infra "
        f"WHERE class IN ({amenity_sql})"
    )


def _fetch_places(
    connection: duckdb.DuckDBPyConnection, bbox: tuple[float, float, float, float]
) -> None:
    log.info("Fetching places/place...")
    sensitive_categories = list(HARD_NO_PLACE_BUFFERS_M.keys()) + list(
        SOFT_SENSITIVE_PLACE_CATEGORIES
    )
    nearby_categories = list(NEARBY_PLACE_CATEGORIES.keys())
    keyword_clauses = " OR ".join(
        f"src.taxonomy.primary ILIKE '%{keyword}%' OR src.names.primary ILIKE '%{keyword}%'"
        for keyword in HARD_NO_NAME_KEYWORDS
    )
    place_categories = [*sensitive_categories, *nearby_categories, "park"]
    connection.execute(
        "CREATE OR REPLACE TEMP TABLE _stg_places AS "
        + _stage_query(
            bbox,
            "places",
            "place",
            "src.id, src.names.primary AS name, src.basic_category, "
            "src.taxonomy.primary AS taxonomy_primary, src.confidence, "
            "src.operating_status, src.geometry",
            f"src.basic_category IN ({_sql_in(place_categories)}) OR ({keyword_clauses})",
        )
    )
    local_keyword_clauses = " OR ".join(
        f"taxonomy_primary ILIKE '%{keyword}%' OR name ILIKE '%{keyword}%'"
        for keyword in HARD_NO_NAME_KEYWORDS
    )
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE places_sensitive AS
        SELECT * FROM _stg_places
        WHERE basic_category IN ({_sql_in(sensitive_categories)}) OR ({local_keyword_clauses})
        """
    )
    exclude_sql = "\n          AND ".join(
        f"name NOT ILIKE '%{pattern}%'" for pattern in EXCLUDED_NEARBY_NAME_PATTERNS
    )
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE places_nearby AS
        SELECT id, name, basic_category, confidence, geometry
        FROM _stg_places
        WHERE basic_category IN ({_sql_in(nearby_categories)})
          AND confidence >= {NEARBY_PLACE_MIN_CONFIDENCE}
          AND operating_status = 'open'
          AND name IS NOT NULL
          AND {exclude_sql}
        """
    )
    connection.execute(
        "CREATE OR REPLACE TABLE park_names AS "
        "SELECT * FROM _stg_places WHERE basic_category = 'park'"
    )


def fetch_overture(*, force: bool = False) -> dict[str, int]:
    """Pull Overture Maps layers into DuckDB and return row counts per table."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = RAW_DIR / "overture_meta.json"
    with connect(load_httpfs=True) as connection:
        if (
            not force
            and all(table_exists(connection, table_name) for table_name in ALL_TABLES)
            and meta_path.exists()
        ):
            counts = {table_name: table_count(connection, table_name) for table_name in ALL_TABLES}
            log.info("Using cached Overture tables in DuckDB: %s", counts)
            return counts

        working_area_bbox = _fetch_working_area(connection)
        _fetch_land_use(connection, working_area_bbox)
        for spec in DIRECT_TABLE_SPECS:
            log.info("Fetching %s/%s -> %s...", spec.theme, spec.feature_type, spec.table_name)
            connection.execute(
                f"CREATE OR REPLACE TABLE {spec.table_name} AS "
                + _stage_query(
                    working_area_bbox,
                    spec.theme,
                    spec.feature_type,
                    spec.select_sql,
                    spec.extra_where,
                )
            )
        _fetch_infrastructure(connection, working_area_bbox)
        _fetch_places(connection, working_area_bbox)

        counts = {table_name: table_count(connection, table_name) for table_name in ALL_TABLES}
        for required_table in REQUIRED_TABLES:
            if counts[required_table] == 0:
                raise RuntimeError(f"Required Overture table '{required_table}' returned 0 rows")

        metadata = {
            "overture_release": OVERTURE_RELEASE,
            "city": CITY_NAME,
            "working_area_bbox_wgs84": list(working_area_bbox),
            "fetched_at_utc": datetime.now(UTC).isoformat(),
            "counts": counts,
        }
        meta_path.write_text(json.dumps(metadata, indent=2) + "\n")
        log.info("Overture fetch complete: %s", counts)
        return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="Fetch Overture Maps layers into DuckDB")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_overture(force=args.force)


if __name__ == "__main__":
    main()
