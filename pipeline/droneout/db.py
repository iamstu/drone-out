"""Shared DuckDB connection, spatial loading, and string/bbox helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import geopandas as gpd
from shapely import wkb

from droneout.config import (
    CITY_BBOX_WGS84,
    DATA_DIR,
    DUCKDB_PATH,
    EXPORT_CRS,
    METRIC_CRS,
    RAW_DIR,
    WORK_DIR,
)


def connect(db_path: Path = DUCKDB_PATH, *, load_httpfs: bool = True) -> duckdb.DuckDBPyConnection:
    """Open the pipeline DuckDB database with spatial (and optionally httpfs) loaded."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    ext_dir = DATA_DIR / "ext"
    ext_dir.mkdir(parents=True, exist_ok=True)

    connection = duckdb.connect(str(db_path))
    connection.execute(f"SET extension_directory = '{ext_dir.as_posix()}';")
    connection.execute("INSTALL spatial; LOAD spatial;")
    if load_httpfs:
        connection.execute("INSTALL httpfs; LOAD httpfs;")
        connection.execute("SET s3_region = 'us-west-2';")
    connection.execute("SET geometry_always_xy = true;")
    return connection


def table_exists(connection: duckdb.DuckDBPyConnection, name: str) -> bool:
    """Return True if a table exists in the main schema."""
    rows = connection.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = 'main' AND table_name = ?",
        [name],
    ).fetchall()
    return len(rows) > 0


_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def table_count(connection: duckdb.DuckDBPyConnection, name: str) -> int:
    """Return row count of a table after verifying `name` is a safe SQL identifier."""
    if not _SAFE_IDENT_RE.fullmatch(name):
        raise ValueError(f"Invalid SQL table identifier: {name!r}")
    return int(connection.execute(f"SELECT count(*) FROM {name}").fetchall()[0][0])


def clean_str(val: object) -> str | None:
    """Normalize DuckDB/pandas string values, turning None/NaN/blank into None."""
    if not isinstance(val, str):
        return None
    stripped = val.strip()
    return stripped if stripped else None


def get_working_bbox() -> tuple[float, float, float, float]:
    """Return the buffered WGS84 working bbox from Overture metadata, else config default."""
    meta_path = RAW_DIR / "overture_meta.json"
    if not meta_path.exists():
        return CITY_BBOX_WGS84
    bbox = json.loads(meta_path.read_text()).get("working_area_bbox_wgs84")
    if not bbox or len(bbox) != 4:
        return CITY_BBOX_WGS84
    return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))


def read_gdf_metric(connection: duckdb.DuckDBPyConnection, query: str) -> gpd.GeoDataFrame:
    """Load a DuckDB query with WKB `geometry` column and project it to METRIC_CRS."""
    cursor = connection.execute(query)
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    if not rows:
        return gpd.GeoDataFrame(columns=columns, geometry="geometry", crs=METRIC_CRS)

    geom_idx = columns.index("geometry")
    geoms = [wkb.loads(bytes(row[geom_idx])) for row in rows]
    records = [
        {col: row[col_idx] for col_idx, col in enumerate(columns) if col_idx != geom_idx}
        for row in rows
    ]
    return gpd.GeoDataFrame(records, geometry=geoms, crs=EXPORT_CRS).to_crs(METRIC_CRS)
