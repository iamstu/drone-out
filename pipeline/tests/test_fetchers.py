"""Offline tests for pipeline fetchers (FAA, DEM, basemap, Overture) and NWS grid resolver."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import httpx
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import Point, box

from droneout import db, fetch_basemap, fetch_dem, fetch_faa, fetch_overture, nws_grid
from droneout.config import EXPORT_CRS


def _make_connect_patch(db_path: Path) -> Any:
    def _patched_connect(**_kwargs: Any) -> duckdb.DuckDBPyConnection:
        return db.connect(db_path=db_path, load_httpfs=False)

    return _patched_connect


def test_fetch_faa_pagination_errors_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "faa.ddb"
    monkeypatch.setattr(fetch_faa, "FAA_RAW_DIR", tmp_path / "faa")
    monkeypatch.setattr(fetch_faa, "connect", _make_connect_patch(db_path))
    monkeypatch.setattr(fetch_faa, "get_working_bbox", lambda: (-105.12, 40.54, -105.04, 40.60))

    # Exercise pagination + error handling directly in _query_arcgis_geojson
    page_calls = {"count": 0}

    def paged_handler(request: httpx.Request) -> httpx.Response:
        page_calls["count"] += 1
        offset = int(request.url.params.get("resultOffset", "0"))
        if offset == 0:
            features = [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [-105.08, 40.58]},
                    "properties": {"NAME": f"Site {i}"},
                }
                for i in range(1000)
            ]
            return httpx.Response(
                200,
                json={
                    "type": "FeatureCollection",
                    "features": features,
                    "exceededTransferLimit": True,
                },
            )
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-105.07, 40.57]},
                        "properties": {"NAME": "Last"},
                    }
                ],
                "exceededTransferLimit": False,
            },
        )

    spec = fetch_faa.FAA_LAYERS[0]
    with httpx.Client(transport=httpx.MockTransport(paged_handler)) as client:
        fc = fetch_faa._query_arcgis_geojson(client, spec, (-105.12, 40.54, -105.04, 40.60))
    assert len(fc["features"]) == 1001
    assert page_calls["count"] == 2

    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(200, json={"error": {"message": "bad"}})
            )
        ) as err_client,
        pytest.raises(RuntimeError, match="FAA ArcGIS error"),
    ):
        fetch_faa._query_arcgis_geojson(err_client, spec, (-105.12, 40.54, -105.04, 40.60))

    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"type": "Other"}))
        ) as bad_client,
        pytest.raises(RuntimeError, match="Unexpected FAA payload"),
    ):
        fetch_faa._query_arcgis_geojson(bad_client, spec, (-105.12, 40.54, -105.04, 40.60))

    # Full fetch_faa: 1 populated layer + 5 empty layers, then cached rerun
    def mock_query(
        _client: httpx.Client,
        layer_spec: fetch_faa.FaaLayerSpec,
        _bbox: tuple[float, float, float, float],
    ) -> dict[str, Any]:
        if layer_spec.table_name == "faa_stadiums":
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-105.088, 40.57]},
                        "properties": {"NAME": "Canvas Stadium"},
                    }
                ],
            }
        return {"type": "FeatureCollection", "features": []}

    monkeypatch.setattr(fetch_faa, "_query_arcgis_geojson", mock_query)
    counts = fetch_faa.fetch_faa(force=True)
    assert counts["faa_stadiums"] == 1
    assert counts["faa_nsr"] == 0

    # Cached rerun should not call _query_arcgis_geojson
    monkeypatch.setattr(
        fetch_faa,
        "_query_arcgis_geojson",
        lambda *_args: pytest.fail("Should have used cached FAA GeoJSON"),
    )
    cached_counts = fetch_faa.fetch_faa(force=False)
    assert cached_counts == counts


def test_fetch_dem_mosaic_reproject_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_dir = tmp_path / "raw"
    work_dir = tmp_path / "work"
    raw_dir.mkdir()
    work_dir.mkdir()

    # Create a tiny local WGS84 GeoTIFF tile simulating USGS n41w106
    tile_path = tmp_path / "source_n41w106.tif"
    elevation = np.full((16, 16), 1520.0, dtype=np.float32)
    elevation[:, 8:] = 1525.0
    transform = from_bounds(-106.0, 40.0, -105.0, 41.0, 16, 16)
    with rasterio.open(
        tile_path,
        "w",
        driver="GTiff",
        height=16,
        width=16,
        count=1,
        dtype="float32",
        crs=EXPORT_CRS,
        transform=transform,
        nodata=fetch_dem.NODATA_VAL,
    ) as dataset:
        dataset.write(elevation, 1)

    monkeypatch.setattr(fetch_dem, "RAW_DIR", raw_dir)
    monkeypatch.setattr(fetch_dem, "WORK_DIR", work_dir)
    monkeypatch.setattr(fetch_dem, "RAW_DEM_PATH", raw_dir / "dem_wgs84.tif")
    monkeypatch.setattr(fetch_dem, "DEM_META_PATH", raw_dir / "dem_meta.json")
    monkeypatch.setattr(fetch_dem, "DEM_UTM_PATH", work_dir / "dem_utm.tif")
    monkeypatch.setattr(fetch_dem, "SLOPE_UTM_PATH", work_dir / "slope_utm.tif")
    monkeypatch.setattr(fetch_dem, "TARGET_RES_M", 500.0)
    monkeypatch.setattr(fetch_dem, "USGS_DEM_URL_TEMPLATE", str(tile_path))
    monkeypatch.setattr(fetch_dem, "get_working_bbox", lambda: (-105.20, 40.50, -105.05, 40.62))

    stats = fetch_dem.fetch_dem(force=True)
    assert stats["elev_min_m"] <= stats["elev_max_m"]
    assert (work_dir / "dem_utm.tif").exists()
    assert (work_dir / "slope_utm.tif").exists()

    # Second call uses cached rasters
    monkeypatch.setattr(
        fetch_dem,
        "_download_dem_mosaic",
        lambda *_args: pytest.fail("Should have used cached DEM rasters"),
    )
    assert fetch_dem.fetch_dem(force=False) == stats


def test_fetch_basemap_missing_cli_fresh_and_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch_basemap, "TILES_DIR", tmp_path / "tiles")
    monkeypatch.setattr(fetch_basemap.shutil, "which", lambda _name: None)
    with pytest.raises(RuntimeError, match="pmtiles"):
        fetch_basemap.fetch_basemap()

    monkeypatch.setattr(fetch_basemap.shutil, "which", lambda _name: "/usr/local/bin/pmtiles")
    commands_run: list[list[str]] = []

    def fake_run(cmd: list[str], *, check: bool = False) -> None:
        assert check is True
        commands_run.append(cmd)
        Path(cmd[3]).write_bytes(b"0" * 1024)

    monkeypatch.setattr(fetch_basemap.subprocess, "run", fake_run)
    sizes = fetch_basemap.fetch_basemap(force=True)
    assert len(commands_run) == 3
    assert set(sizes.keys()) == {"base", "buildings", "transportation"}

    # Cached rerun should invoke subprocess 0 times
    commands_run.clear()
    cached_sizes = fetch_basemap.fetch_basemap(force=False)
    assert commands_run == []
    assert cached_sizes == sizes


def test_nws_grid_retry_error_and_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "nws.ddb"
    monkeypatch.setattr(nws_grid, "RAW_DIR", tmp_path)
    monkeypatch.setattr(nws_grid, "NWS_CACHE_PATH", tmp_path / "nws_grid_cache.json")
    monkeypatch.setattr(nws_grid, "connect", _make_connect_patch(db_path))
    monkeypatch.setattr(nws_grid.time, "sleep", lambda _sec: None)

    # Empty spot_features raises RuntimeError
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        connection.execute("CREATE TABLE spot_features (spot_id VARCHAR, payload VARCHAR)")
    with pytest.raises(RuntimeError, match="No rows in spot_features"):
        nws_grid.resolve_nws_grids()

    # Exercise retry (503 -> 200) and permanent failure (404) in _fetch_point_grid
    attempts = {"n": 0}

    def retry_handler(_request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(503)
        return httpx.Response(
            200, json={"properties": {"gridId": "BOU", "gridX": 63, "gridY": 100}}
        )

    with httpx.Client(transport=httpx.MockTransport(retry_handler)) as client:
        cell = nws_grid._fetch_point_grid(client, 40.58, -105.08)
    assert cell == {"office": "BOU", "x": 63, "y": 100}
    assert attempts["n"] == 2

    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _req: httpx.Response(404))
        ) as fail_client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        nws_grid._fetch_point_grid(fail_client, 40.58, -105.08)

    # Insert 2 nearby spots sharing 1 bucket, run fresh + cached resolve_nws_grids
    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        connection.executemany(
            "INSERT INTO spot_features VALUES (?, ?)",
            [
                ("spot-1", json.dumps({"lat": 40.581, "lon": -105.081})),
                ("spot-2", json.dumps({"lat": 40.582, "lon": -105.082})),
            ],
        )

    monkeypatch.setattr(
        nws_grid,
        "_fetch_point_grid",
        lambda _client, _lat, _lon: {"office": "BOU", "x": 63, "y": 100},
    )
    first_summary = nws_grid.resolve_nws_grids(force=True)
    assert first_summary == {"spots": 2, "api_lookups": 1, "unique_nws_cells": 1}

    second_summary = nws_grid.resolve_nws_grids(force=False)
    assert second_summary == {"spots": 2, "api_lookups": 0, "unique_nws_cells": 1}


def test_fetch_overture_helpers_and_cached_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert fetch_overture._sql_in(("park", "o'connor")) == "'park', 'o''connor'"
    query = fetch_overture._stage_query(
        (-105.1, 40.5, -105.0, 40.6),
        "base",
        "land_use",
        "src.id",
        "src.class = 'park'",
    )
    assert "theme=base/type=land_use" in query
    assert "AND (src.class = 'park')" in query

    # Cached path returns table counts without S3 access
    db_path = tmp_path / "overture.ddb"
    monkeypatch.setattr(fetch_overture, "RAW_DIR", tmp_path)
    monkeypatch.setattr(fetch_overture, "connect", _make_connect_patch(db_path))
    (tmp_path / "overture_meta.json").write_text(json.dumps({"overture_release": "2026-11-18.0"}))

    with db.connect(db_path=db_path, load_httpfs=False) as connection:
        for table_name in fetch_overture.ALL_TABLES:
            connection.execute(f"CREATE TABLE {table_name} (id VARCHAR, geom GEOMETRY)")
            connection.execute(
                f"INSERT INTO {table_name} VALUES ('1', ST_GeomFromWKB(?))",
                [
                    Point(-105.08, 40.58).wkb
                    if table_name != "city_boundary"
                    else box(-105.1, 40.5, -105.0, 40.6).wkb
                ],
            )

    counts = fetch_overture.fetch_overture(force=False)
    assert all(counts[name] == 1 for name in fetch_overture.ALL_TABLES)
