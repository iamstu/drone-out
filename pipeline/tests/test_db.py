"""Unit tests for DuckDB connection, spatial loading, and helper utilities."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest
from shapely.geometry import Point

from droneout import db
from droneout.config import CITY_BBOX_WGS84, METRIC_CRS


def test_clean_str_normalizes_values() -> None:
    assert db.clean_str(None) is None
    assert db.clean_str(123) is None
    assert db.clean_str(float("nan")) is None
    assert db.clean_str("   ") is None
    assert db.clean_str("  City Park  ") == "City Park"


def test_table_exists_and_table_count_and_sql_guard() -> None:
    connection = duckdb.connect(":memory:")
    try:
        assert db.table_exists(connection, "missing_table") is False
        connection.execute("CREATE TABLE sample_spots (id INTEGER)")
        connection.execute("INSERT INTO sample_spots VALUES (1), (2), (3)")
        assert db.table_exists(connection, "sample_spots") is True
        assert db.table_count(connection, "sample_spots") == 3

        with pytest.raises(ValueError, match="Invalid SQL table identifier"):
            db.table_count(connection, "sample_spots; DROP TABLE sample_spots")
    finally:
        connection.close()


def test_get_working_bbox_handles_missing_invalid_and_valid_meta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db, "RAW_DIR", tmp_path)
    assert db.get_working_bbox() == CITY_BBOX_WGS84

    meta_path = tmp_path / "overture_meta.json"
    meta_path.write_text(json.dumps({"working_area_bbox_wgs84": [1, 2]}))
    assert db.get_working_bbox() == CITY_BBOX_WGS84

    meta_path.write_text(json.dumps({"working_area_bbox_wgs84": [-105.2, 40.4, -104.9, 40.7]}))
    assert db.get_working_bbox() == (-105.2, 40.4, -104.9, 40.7)


def test_connect_and_read_gdf_metric(tmp_path: Path) -> None:
    db_path = tmp_path / "test.ddb"
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        connection.execute("CREATE TABLE pts (name VARCHAR, geom GEOMETRY)")
        empty_gdf = db.read_gdf_metric(
            connection, "SELECT name, ST_AsWKB(geom) AS geometry FROM pts"
        )
        assert len(empty_gdf) == 0
        assert empty_gdf.crs == METRIC_CRS

        point_wkb = Point(-105.0844, 40.5853).wkb
        connection.execute("INSERT INTO pts VALUES (?, ST_GeomFromWKB(?))", ["FoCo", point_wkb])
        loaded_gdf = db.read_gdf_metric(
            connection, "SELECT name, ST_AsWKB(geom) AS geometry FROM pts"
        )
        assert len(loaded_gdf) == 1
        assert loaded_gdf.iloc[0]["name"] == "FoCo"
        assert loaded_gdf.crs == METRIC_CRS
        # UTM Zone 13N easting for -105.0844 is ~492,800 m
        assert 480_000 < loaded_gdf.geometry.iloc[0].x < 510_000
