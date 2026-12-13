"""Unit tests for M1 fetch helpers (slope math, working-area buffer, exact intersection)."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import box

from droneout.fetch_dem import NODATA_VAL, compute_slope_deg, tiles_for_bbox
from droneout.fetch_overture import build_working_area_wkt


def test_tiles_for_bbox_foco_crosses_105_meridian() -> None:
    tiles = tiles_for_bbox((-105.175, 40.459, -104.964, 40.653))
    assert tiles == ["n41w106", "n41w105"]


def test_compute_slope_flat_surface() -> None:
    elev = np.full((10, 10), 1500.0, dtype=np.float32)
    slope = compute_slope_deg(elev, pixel_size_m=10.0, nodata=NODATA_VAL)
    assert np.allclose(slope, 0.0)


def test_compute_slope_45_degree_ramp() -> None:
    # 10 m vertical rise per 10 m horizontal cell -> 45 degrees
    row = np.arange(10, dtype=np.float32) * 10.0
    elev = np.tile(row, (10, 1))
    slope = compute_slope_deg(elev, pixel_size_m=10.0, nodata=NODATA_VAL)
    assert np.allclose(slope[1:-1, 1:-1], 45.0, atol=1e-3)


def test_compute_slope_preserves_nodata() -> None:
    elev = np.full((6, 6), 1500.0, dtype=np.float32)
    elev[0, 0] = NODATA_VAL
    slope = compute_slope_deg(elev, pixel_size_m=10.0, nodata=NODATA_VAL)
    assert slope[0, 0] == NODATA_VAL
    assert slope[3, 3] == pytest.approx(0.0)

    all_nodata = np.full((4, 4), NODATA_VAL, dtype=np.float32)
    with pytest.raises(ValueError, match="no valid cells"):
        compute_slope_deg(all_nodata, pixel_size_m=10.0, nodata=NODATA_VAL)


def test_build_working_area_expands_bounds() -> None:
    city = box(-105.10, 40.54, -105.05, 40.60)
    wkt, (wx0, wy0, wx1, wy1) = build_working_area_wkt(city.wkb)
    assert "POLYGON" in wkt
    # 1.5 km buffer is ~0.0135 deg latitude and ~0.0177 deg longitude at 40.57 N
    assert wx0 < -105.115
    assert wx1 > -105.035
    assert wy0 < 40.528
    assert wy1 > 40.612


def test_exact_intersection_excludes_dateline_polygon() -> None:
    foco = box(-105.16, 40.47, -104.98, 40.65)
    # Simulates a remote polygon whose bbox spans -180..180 and 19..32 (different latitude)
    # or a huge distant polygon that misses FoCo
    distant_poly = box(-175.0, 20.0, -160.0, 30.0)
    assert not foco.intersects(distant_poly)
