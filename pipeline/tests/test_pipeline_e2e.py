"""Offline end-to-end tests for candidates, features, and export using synthetic data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import LineString, Point, box
from shapely.geometry.base import BaseGeometry

from droneout import candidates, db, export, features
from droneout.config import EXPORT_CRS, METRIC_CRS
from droneout.fetch_dem import NODATA_VAL
from droneout.overrides import load_overrides

# Base origin in UTM Zone 13N (central Fort Collins)
ORIGIN_X = 492_000.0
ORIGIN_Y = 4_492_000.0


def _utm_to_wgs84_wkb(geometry: BaseGeometry) -> bytes:
    projected = gpd.GeoSeries([geometry], crs=METRIC_CRS).to_crs(EXPORT_CRS).iloc[0]
    return bytes(projected.wkb)


def _utm_box(dx0: float, dy0: float, dx1: float, dy1: float) -> bytes:
    return _utm_to_wgs84_wkb(box(ORIGIN_X + dx0, ORIGIN_Y + dy0, ORIGIN_X + dx1, ORIGIN_Y + dy1))


def _utm_point(dx: float, dy: float) -> bytes:
    return _utm_to_wgs84_wkb(Point(ORIGIN_X + dx, ORIGIN_Y + dy))


def _utm_line(coords: list[tuple[float, float]]) -> bytes:
    return _utm_to_wgs84_wkb(LineString([(ORIGIN_X + dx, ORIGIN_Y + dy) for dx, dy in coords]))


def _seed_synthetic_duckdb(db_path: Path) -> None:
    """Populate a miniature synthetic M1 DuckDB database covering all pipeline branches."""
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        connection.execute(
            "CREATE TABLE candidates_raw ("
            "id VARCHAR, name VARCHAR, subtype VARCHAR, class VARCHAR, "
            "surface VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO candidates_raw VALUES (?, ?, ?, ?, ?, ST_GeomFromWKB(?))",
            [
                # 1) Named park + adjacent managed grass lawn
                ("park-1", "City Park", "park", "park", "grass", _utm_box(0, 0, 120, 120)),
                ("lawn-1", None, "managed", "grass", None, _utm_box(120, 20, 160, 80)),
                # 2) Unnamed pitch near a park_names POI -> picks POI name
                ("pitch-1", None, "park", "pitch", None, _utm_box(300, 0, 380, 80)),
                # 3) Unnamed recreation_ground near a named road -> picks road fallback name
                (
                    "rec-1",
                    None,
                    "recreation",
                    "recreation_ground",
                    None,
                    _utm_box(600, 0, 680, 80),
                ),
                # 4) Narrow strip (<12 m inscribed radius) -> dropped for radius
                ("strip-1", "Tiny Strip", "park", "park", None, _utm_box(0, 300, 100, 316)),
                # 5) Small park fully covered by a building -> dropped as fully_obstructed
                ("covered-1", "Covered Lot", "park", "park", None, _utm_box(300, 300, 320, 320)),
            ],
        )

        connection.execute(
            "CREATE TABLE avoid_areas ("
            "id VARCHAR, name VARCHAR, subtype VARCHAR, class VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO avoid_areas VALUES (?, ?, ?, ?, ST_GeomFromWKB(?))",
            [
                ("av-1", "Neighborhood", "residential", "residential", _utm_box(170, 0, 210, 80)),
                ("av-2", "Old Cemetery", "cemetery", "cemetery", _utm_box(900, 0, 950, 50)),
                ("av-3", "Tot Lot", "recreation", "playground", _utm_box(900, 100, 910, 110)),
            ],
        )

        connection.execute(
            "CREATE TABLE buildings (height DOUBLE, num_floors DOUBLE, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO buildings VALUES (?, ?, ST_GeomFromWKB(?))",
            [
                (18.0, None, _utm_box(-40, 0, -25, 20)),
                (None, 3.0, _utm_box(-40, 40, -25, 60)),
                (None, None, _utm_box(295, 295, 325, 325)),  # covers covered-1
            ],
        )

        connection.execute("CREATE TABLE trees (subtype VARCHAR, class VARCHAR, geometry GEOMETRY)")
        connection.executemany(
            "INSERT INTO trees VALUES (?, ?, ST_GeomFromWKB(?))",
            [
                ("tree", "tree", _utm_point(10, 10)),
                ("tree", "tree_row", _utm_line([(10, 25), (30, 25)])),
                ("forest", "wood", _utm_box(10, 90, 25, 105)),
            ],
        )

        connection.execute(
            "CREATE TABLE power (name VARCHAR, subtype VARCHAR, class VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO power VALUES (?, ?, ?, ST_GeomFromWKB(?))",
            [
                (None, "power", "power_line", _utm_line([(250, -20), (250, 120)])),
                (None, "power", "tower", _utm_point(250, 50)),
                ("North Substation", "power", "substation", _utm_box(640, 20, 660, 40)),
            ],
        )

        connection.execute(
            "CREATE TABLE roads (name VARCHAR, subtype VARCHAR, class VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO roads VALUES (?, ?, ?, ST_GeomFromWKB(?))",
            [
                ("Mulberry Street", "road", "secondary", _utm_line([(550, -30), (720, -30)])),
                (None, "road", "footway", _utm_line([(0, -15), (120, -15)])),
            ],
        )

        connection.execute("CREATE TABLE water (geometry GEOMETRY)")
        connection.execute(
            "INSERT INTO water VALUES (ST_GeomFromWKB(?))",
            [_utm_box(10, 125, 30, 140)],
        )

        connection.execute("CREATE TABLE park_names (name VARCHAR, geometry GEOMETRY)")
        connection.execute(
            "INSERT INTO park_names VALUES (?, ST_GeomFromWKB(?))",
            ["Spring Field", _utm_point(340, 40)],
        )

        connection.execute("CREATE TABLE helipads (name VARCHAR, geometry GEOMETRY)")
        connection.execute(
            "INSERT INTO helipads VALUES (?, ST_GeomFromWKB(?))",
            ["Medical Helipad", _utm_point(400, 400)],
        )

        connection.execute("CREATE TABLE amenities (class VARCHAR, geometry GEOMETRY)")
        connection.executemany(
            "INSERT INTO amenities VALUES (?, ST_GeomFromWKB(?))",
            [
                ("toilets", _utm_point(60, 10)),
                ("drinking_water", _utm_point(65, 10)),
                ("parking", _utm_point(70, 10)),
            ],
        )

        connection.execute(
            "CREATE TABLE places_sensitive ("
            "name VARCHAR, basic_category VARCHAR, taxonomy_primary VARCHAR, "
            "operating_status VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO places_sensitive VALUES (?, ?, ?, ?, ST_GeomFromWKB(?))",
            [
                ("Veterans Memorial", "landmark", "memorial", "open", _utm_point(630, 40)),
                ("Poudre Hospital", "hospital", "hospital", "open", _utm_point(340, 95)),
                ("Old Museum", "museum", "museum", "permanently_closed", _utm_point(60, 60)),
            ],
        )

        connection.execute(
            "CREATE TABLE places_nearby (name VARCHAR, basic_category VARCHAR, geometry GEOMETRY)"
        )
        connection.executemany(
            "INSERT INTO places_nearby VALUES (?, ?, ST_GeomFromWKB(?))",
            [
                ("Bean Cycle Coffee", "coffee_shop", _utm_point(100, 60)),
                ("Bean Cycle Coffee", "coffee_shop", _utm_point(105, 60)),  # deduped by name
                ("First Bank ATM", "coffee_shop", _utm_point(110, 60)),  # excluded by pattern
            ],
        )

        connection.execute(
            "CREATE TABLE protected (id VARCHAR, name VARCHAR, class VARCHAR, geometry GEOMETRY)"
        )
        connection.execute(
            "INSERT INTO protected VALUES (?, ?, ?, ST_GeomFromWKB(?))",
            ["prot-1", "Pineridge Natural Area", "nature_reserve", _utm_box(1200, 0, 1300, 100)],
        )

        connection.execute(
            "CREATE TABLE faa_uas_grid (CEILING INTEGER, APT1_NAME VARCHAR, geom GEOMETRY)"
        )
        connection.execute(
            "INSERT INTO faa_uas_grid VALUES (?, ?, ST_GeomFromWKB(?))",
            [200, "Northern Colorado Rgnl", _utm_box(-100, -100, 800, 400)],
        )

        connection.execute("CREATE TABLE faa_stadiums (NAME VARCHAR, geom GEOMETRY)")
        connection.execute(
            "INSERT INTO faa_stadiums VALUES (?, ST_GeomFromWKB(?))",
            ["Canvas Stadium", _utm_point(500, 500)],
        )

        connection.execute(
            "CREATE TABLE faa_fixed_sites ("
            "SITE_NAME VARCHAR, BOUNDARY DOUBLE, CEILING INTEGER, geom GEOMETRY)"
        )
        connection.execute(
            "INSERT INTO faa_fixed_sites VALUES (?, ?, ?, ST_GeomFromWKB(?))",
            ["FoCo RC Field", 300.0, 400, _utm_point(2500, 2500)],  # outside DEM -> fallback elev
        )

        connection.execute("CREATE TABLE faa_nsr (name VARCHAR, geom GEOMETRY)")
        connection.execute(
            "INSERT INTO faa_nsr VALUES (?, ST_GeomFromWKB(?))",
            ["NSR", _utm_box(1500, 0, 1600, 100)],
        )


def _write_synthetic_rasters(dem_path: Path, slope_path: Path) -> None:
    """Write small 10 m UTM DEM & slope GeoTIFFs covering the main synthetic parks."""
    transform = from_bounds(
        ORIGIN_X - 100, ORIGIN_Y - 100, ORIGIN_X + 1400, ORIGIN_Y + 500, 150, 60
    )
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "height": 60,
        "width": 150,
        "count": 1,
        "dtype": "float32",
        "crs": METRIC_CRS,
        "transform": transform,
        "nodata": NODATA_VAL,
    }
    with rasterio.open(dem_path, "w", **profile) as dem_ds:
        dem_ds.write(np.full((60, 150), 1525.0, dtype=np.float32), 1)
    with rasterio.open(slope_path, "w", **profile) as slope_ds:
        slope_ds.write(np.full((60, 150), 1.5, dtype=np.float32), 1)


def test_candidates_features_and_export_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "pipeline.ddb"
    dem_path = tmp_path / "dem_utm.tif"
    slope_path = tmp_path / "slope_utm.tif"
    preview_path = tmp_path / "candidates_preview.geojson"
    web_data_dir = tmp_path / "web_data"
    overrides_path = tmp_path / "overrides.json"

    _seed_synthetic_duckdb(db_path)
    _write_synthetic_rasters(dem_path, slope_path)

    def patched_connect(**_kwargs: Any) -> duckdb.DuckDBPyConnection:
        return db.connect(db_path=db_path, load_httpfs=False)

    # 1) Candidates stage
    monkeypatch.setattr(candidates, "connect", patched_connect)
    monkeypatch.setattr(candidates, "PREVIEW_GEOJSON_PATH", preview_path)
    cand_summary = candidates.build_candidates()
    assert cand_summary["launch_spots"] == 3
    assert cand_summary["dropped_areas"] == 2
    assert preview_path.exists()

    # 2) Features stage
    monkeypatch.setattr(features, "connect", patched_connect)
    monkeypatch.setattr(features, "DEM_UTM_PATH", dem_path)
    monkeypatch.setattr(features, "SLOPE_UTM_PATH", slope_path)
    spot_count = features.compute_all_features()
    # 3 park spots + 1 protected natural area + 1 FAA club field = 5 spots
    assert spot_count == 5

    # Populate spot_nws_grid for export
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        spot_ids = [
            row[0] for row in connection.execute("SELECT spot_id FROM spot_features").fetchall()
        ]
        connection.execute(
            "CREATE TABLE spot_nws_grid "
            "(spot_id VARCHAR, office VARCHAR, grid_x INTEGER, grid_y INTEGER)"
        )
        connection.executemany(
            "INSERT INTO spot_nws_grid VALUES (?, 'BOU', 63, 100)",
            [(spot_id,) for spot_id in spot_ids],
        )

    # Write a sample override targeting the first spot
    overrides_path.write_text(
        json.dumps(
            {
                "overrides": [
                    {
                        "spot_id": spot_ids[0],
                        "force_nofly": False,
                        "note": "Verified open grass",
                        "reported_at": "2026-12-13",
                    }
                ]
            }
        )
    )

    # 3) Export stage
    monkeypatch.setattr(export, "connect", patched_connect)
    monkeypatch.setattr(export, "WEB_DATA_DIR", web_data_dir)
    monkeypatch.setattr(export, "RAW_DIR", tmp_path)
    monkeypatch.setattr(export, "load_overrides", lambda: load_overrides(overrides_path))

    export_summary = export.export_all()
    assert export_summary["total_spots"] == 5
    assert export_summary["overlay_features"] == 3  # 1 FAA grid + 1 protected + 1 stadium ring
    assert (web_data_dir / "spots.geojson").exists()
    assert (web_data_dir / "overlays.geojson").exists()
    assert (web_data_dir / "meta.json").exists()

    spots_json = json.loads((web_data_dir / "spots.geojson").read_text())
    names = {feature["properties"]["name"] for feature in spots_json["features"]}
    assert "City Park" in names
    assert "Spring Field" in names
    assert "Unnamed open space near Mulberry Street" in names
    assert "Pineridge Natural Area" in names
    assert "FoCo RC Field" in names

    # Verify export error guards
    with pytest.raises(RuntimeError, match="Duplicate spot_id"):
        export._assert_unique_ids([("dup",), ("dup",)])

    monkeypatch.setattr(
        export.subprocess,
        "check_output",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("no git")),
    )
    assert export._git_sha() == "unknown"


def test_build_candidates_clips_edge_parks_to_working_area(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "clip.ddb"
    preview_path = tmp_path / "preview.geojson"
    _seed_synthetic_duckdb(db_path)
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        connection.execute("CREATE TABLE working_area (geometry GEOMETRY)")
        # Include only City Park [0..160] and exclude eastern parks [300..680]
        connection.execute(
            "INSERT INTO working_area VALUES (ST_GeomFromWKB(?))",
            [_utm_box(-50, -50, 200, 200)],
        )

    def patched_connect(**_kwargs: Any) -> duckdb.DuckDBPyConnection:
        return db.connect(db_path=db_path, load_httpfs=False)

    monkeypatch.setattr(candidates, "connect", patched_connect)
    monkeypatch.setattr(candidates, "PREVIEW_GEOJSON_PATH", preview_path)
    summary = candidates.build_candidates()
    assert summary["launch_spots"] == 1
