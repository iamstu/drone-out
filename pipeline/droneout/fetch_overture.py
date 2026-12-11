"""Fetch Overture Maps layers for Fort Collins into DuckDB (Milestone M1).

Uses a two-stage spatial filter (Parquet bbox pruning + exact ST_Intersects against
the buffered city boundary) to exclude dateline-spanning and oversized polygons.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime

import geopandas as gpd
from shapely import wkb

from droneout.config import (
    CITY_BBOX_WGS84,
    CITY_NAME,
    EXPORT_CRS,
    HARD_NO_NAME_KEYWORDS,
    HARD_NO_PLACE_BUFFERS_M,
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


def _sql_in(values: tuple[str, ...] | list[str]) -> str:
    escaped = [v.replace("'", "''") for v in values]
    return ", ".join(f"'{v}'" for v in escaped)


def build_working_area_wkt(city_wkb: bytes) -> tuple[str, tuple[float, float, float, float]]:
    """Buffer the city polygon in metric CRS and return (working_area_wkt, wgs84_bbox)."""
    city_geom = wkb.loads(city_wkb)
    buffered_wgs84 = (
        gpd.GeoSeries([city_geom], crs=EXPORT_CRS)
        .to_crs(METRIC_CRS)
        .buffer(WORKING_AREA_BUFFER_M)
        .to_crs(EXPORT_CRS)
        .iloc[0]
    )
    return buffered_wgs84.wkt, buffered_wgs84.bounds


def fetch_overture(*, force: bool = False) -> dict[str, int]:
    """Pull Overture Maps layers into DuckDB and return row counts per table."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = RAW_DIR / "overture_meta.json"
    con = connect(load_httpfs=True)

    try:
        if not force and all(table_exists(con, t) for t in ALL_TABLES) and meta_path.exists():
            counts = {t: table_count(con, t) for t in ALL_TABLES}
            log.info("Using cached Overture tables in DuckDB: %s", counts)
            return counts

        x0, y0, x1, y1 = CITY_BBOX_WGS84
        log.info("Fetching %s city boundary from Overture %s...", CITY_NAME, OVERTURE_RELEASE)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE city_boundary AS
            SELECT id, names.primary AS name, geometry
            FROM read_parquet(
                '{OVERTURE_S3_PREFIX}/theme=divisions/type=division_area/*',
                hive_partitioning=1
            )
            WHERE bbox.xmin < {x1} AND bbox.xmax > {x0}
              AND bbox.ymin < {y1} AND bbox.ymax > {y0}
              AND subtype = 'locality'
              AND names.primary = '{CITY_NAME}'
            """
        )
        if table_count(con, "city_boundary") == 0:
            raise RuntimeError(f"City boundary for '{CITY_NAME}' not found in Overture divisions")

        city_wkb = bytes(
            con.execute("SELECT ST_AsWKB(geometry) FROM city_boundary LIMIT 1").fetchall()[0][0]
        )
        work_wkt, (wx0, wy0, wx1, wy1) = build_working_area_wkt(city_wkb)

        con.execute(
            """
            CREATE OR REPLACE TABLE working_area AS
            SELECT ST_SetCRS(ST_GeomFromText(?), 'OGC:CRS84') AS geometry
            """,
            [work_wkt],
        )
        log.info(
            "Working area buffered by %.0f m -> bbox (%.4f, %.4f, %.4f, %.4f)",
            WORKING_AREA_BUFFER_M,
            wx0,
            wy0,
            wx1,
            wy1,
        )

        def stage_query(theme: str, ftype: str, select_sql: str, extra_where: str = "") -> str:
            where_extra = f" AND ({extra_where})" if extra_where else ""
            return f"""
            SELECT {select_sql}
            FROM read_parquet(
                '{OVERTURE_S3_PREFIX}/theme={theme}/type={ftype}/*',
                hive_partitioning=1
            ) src, working_area wa
            WHERE src.bbox.xmin < {wx1} AND src.bbox.xmax > {wx0}
              AND src.bbox.ymin < {wy1} AND src.bbox.ymax > {wy0}
              AND ST_Intersects(src.geometry, wa.geometry)
              {where_extra}
            """

        # 1. base/land_use -> candidates_raw, avoid_areas, protected
        log.info("Fetching base/land_use...")
        con.execute(
            "CREATE OR REPLACE TEMP TABLE _stg_landuse AS "
            + stage_query(
                "base",
                "land_use",
                "src.id, src.names.primary AS name, src.subtype, src.class, "
                "src.surface, src.geometry",
            )
        )
        con.execute(
            """
            CREATE OR REPLACE TABLE candidates_raw AS
            SELECT * FROM _stg_landuse
            WHERE class IN ('park', 'pitch', 'recreation_ground', 'meadow')
               OR (class = 'grass' AND subtype = 'managed')
            """
        )
        con.execute(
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
        con.execute(
            """
            CREATE OR REPLACE TABLE protected AS
            SELECT * FROM _stg_landuse
            WHERE subtype = 'protected'
            """
        )

        # 2. buildings/building -> buildings
        log.info("Fetching buildings/building...")
        con.execute(
            "CREATE OR REPLACE TABLE buildings AS "
            + stage_query(
                "buildings",
                "building",
                "src.id, src.names.primary AS name, src.height, src.num_floors, src.geometry",
            )
        )

        # 3. base/land -> trees
        log.info("Fetching base/land (trees & forests)...")
        con.execute(
            "CREATE OR REPLACE TABLE trees AS "
            + stage_query(
                "base",
                "land",
                "src.id, src.subtype, src.class, src.geometry",
                "src.subtype IN ('tree', 'forest') "
                "OR src.class IN ('wood', 'forest', 'tree', 'tree_row')",
            )
        )

        # 4. base/infrastructure -> power, helipads, amenities
        log.info("Fetching base/infrastructure...")
        con.execute(
            "CREATE OR REPLACE TEMP TABLE _stg_infra AS "
            + stage_query(
                "base",
                "infrastructure",
                "src.id, src.names.primary AS name, src.subtype, "
                "src.class, src.height, src.geometry",
                "src.subtype IN ('power', 'communication') "
                "OR src.class IN ('helipad', 'toilets', 'drinking_water', 'parking')",
            )
        )
        con.execute(
            "CREATE OR REPLACE TABLE power AS SELECT * FROM _stg_infra "
            "WHERE subtype IN ('power', 'communication')"
        )
        con.execute(
            "CREATE OR REPLACE TABLE helipads AS SELECT * FROM _stg_infra WHERE class = 'helipad'"
        )
        con.execute(
            "CREATE OR REPLACE TABLE amenities AS SELECT * FROM _stg_infra "
            "WHERE class IN ('toilets', 'drinking_water', 'parking')"
        )

        # 5. base/water -> water
        log.info("Fetching base/water...")
        con.execute(
            "CREATE OR REPLACE TABLE water AS "
            + stage_query(
                "base",
                "water",
                "src.id, src.names.primary AS name, src.subtype, src.class, src.geometry",
            )
        )

        # 6. transportation/segment -> roads
        log.info("Fetching transportation/segment...")
        con.execute(
            "CREATE OR REPLACE TABLE roads AS "
            + stage_query(
                "transportation",
                "segment",
                "src.id, src.names.primary AS name, src.subtype, src.class, src.geometry",
                "src.subtype IN ('road', 'rail')",
            )
        )

        # 7. places/place -> places_sensitive, places_nearby, park_names
        log.info("Fetching places/place...")
        sensitive_cats = list(HARD_NO_PLACE_BUFFERS_M.keys()) + list(
            SOFT_SENSITIVE_PLACE_CATEGORIES
        )
        nearby_cats = list(NEARBY_PLACE_CATEGORIES.keys())
        kw_clauses = " OR ".join(
            f"src.taxonomy.primary ILIKE '%{kw}%' OR src.names.primary ILIKE '%{kw}%'"
            for kw in HARD_NO_NAME_KEYWORDS
        )
        con.execute(
            "CREATE OR REPLACE TEMP TABLE _stg_places AS "
            + stage_query(
                "places",
                "place",
                "src.id, src.names.primary AS name, src.basic_category, "
                "src.taxonomy.primary AS taxonomy_primary, src.confidence, "
                "src.operating_status, src.geometry",
                f"src.basic_category IN ({_sql_in(sensitive_cats + nearby_cats + ['park'])}) "
                f"OR ({kw_clauses})",
            )
        )
        kw_local = " OR ".join(
            f"taxonomy_primary ILIKE '%{kw}%' OR name ILIKE '%{kw}%'"
            for kw in HARD_NO_NAME_KEYWORDS
        )
        con.execute(
            f"""
            CREATE OR REPLACE TABLE places_sensitive AS
            SELECT * FROM _stg_places
            WHERE basic_category IN ({_sql_in(sensitive_cats)}) OR ({kw_local})
            """
        )
        con.execute(
            f"""
            CREATE OR REPLACE TABLE places_nearby AS
            SELECT id, name, basic_category, confidence, geometry
            FROM _stg_places
            WHERE basic_category IN ({_sql_in(nearby_cats)})
              AND confidence >= {NEARBY_PLACE_MIN_CONFIDENCE}
              AND operating_status = 'open'
              AND name IS NOT NULL
              AND name NOT ILIKE '%ATM%'
              AND name NOT ILIKE '%Bank%'
              AND name NOT ILIKE '%School%'
              AND name NOT ILIKE '%LLC%'
            """
        )
        con.execute(
            "CREATE OR REPLACE TABLE park_names AS "
            "SELECT * FROM _stg_places WHERE basic_category = 'park'"
        )

        counts = {t: table_count(con, t) for t in ALL_TABLES}
        for req in REQUIRED_TABLES:
            if counts[req] == 0:
                raise RuntimeError(f"Required Overture table '{req}' returned 0 rows")

        meta = {
            "overture_release": OVERTURE_RELEASE,
            "city": CITY_NAME,
            "working_area_bbox_wgs84": [wx0, wy0, wx1, wy1],
            "fetched_at_utc": datetime.now(UTC).isoformat(),
            "counts": counts,
        }
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")
        log.info("Overture fetch complete: %s", counts)
        return counts
    finally:
        con.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Fetch Overture Maps layers into DuckDB")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_overture(force=args.force)


if __name__ == "__main__":
    main()
