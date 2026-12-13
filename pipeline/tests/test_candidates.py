"""Synthetic geometry unit tests for M2 candidate launch-circle discovery."""

from __future__ import annotations

import geopandas as gpd
import pytest
from shapely.geometry import GeometryCollection, LineString, Point, Polygon, box

from droneout.candidates import _pick_name
from droneout.candidates_geom import (
    buffer_obstacles,
    extract_polygons,
    find_launch_points,
    make_spot_id,
    subtract_obstacles,
)
from droneout.config import METRIC_CRS
from droneout.db import clean_str


def test_square_park_no_obstacles() -> None:
    park = box(0.0, 0.0, 100.0, 100.0)
    spots = find_launch_points(park)
    assert len(spots) == 1
    sp = spots[0]
    assert sp.clear_radius_m == pytest.approx(50.0, abs=1.0)
    assert sp.launch_point.x == pytest.approx(50.0, abs=1.0)
    assert sp.launch_point.y == pytest.approx(50.0, abs=1.0)


def test_square_park_with_corner_building_shifts_launch_point() -> None:
    park = box(0.0, 0.0, 100.0, 100.0)
    # 20x20 m building in SW corner, buffered by 10 m -> covers [0..30, 0..30]
    bldg_buffered = box(0.0, 0.0, 20.0, 20.0).buffer(10.0)
    open_geom = subtract_obstacles(park, [bldg_buffered])
    spots = find_launch_points(open_geom)
    assert len(spots) == 1
    sp = spots[0]
    # Launch center should shift toward NE away from the SW building
    assert sp.launch_point.x > 50.0
    assert sp.launch_point.y > 50.0
    assert 35.0 <= sp.clear_radius_m <= 48.0
    # Clear circle must stay outside the buffered obstacle (within tolerance)
    assert sp.launch_point.distance(bldg_buffered) >= sp.clear_radius_m - 1.5


def test_power_line_splits_large_park_into_two_zones() -> None:
    # 260 x 260 m park (6.76 ha > 4 ha multi-spot threshold)
    park = box(0.0, 0.0, 260.0, 260.0)
    # Horizontal power line across y=130 buffered by 25 m -> clears y in [105..155]
    power_line_buf = LineString([(0.0, 130.0), (260.0, 130.0)]).buffer(25.0)
    open_geom = subtract_obstacles(park, [power_line_buf])
    parts = extract_polygons(open_geom)
    assert len(parts) == 2

    spots = find_launch_points(open_geom)
    assert len(spots) >= 2
    ys = sorted(sp.launch_point.y for sp in spots)
    # One launch point in the south half (< 105), one in the north half (> 155)
    assert ys[0] < 105.0
    assert ys[-1] > 155.0
    for sp in spots:
        assert sp.clear_radius_m == pytest.approx(52.5, abs=1.5)


def test_narrow_strip_below_min_radius_is_dropped() -> None:
    # 100 m x 20 m strip -> max inscribed radius is 10 m < 12 m cutoff
    strip = box(0.0, 0.0, 100.0, 20.0)
    spots = find_launch_points(strip)
    assert spots == []


def test_make_spot_id_deterministic_and_order_independent() -> None:
    a = make_spot_id(["id-2", "id-1"], 0)
    b = make_spot_id(["id-1", "id-2", "id-1"], 0)
    c = make_spot_id(["id-1", "id-2"], 1)
    assert a == b
    assert a != c
    assert a.startswith("foco-")


def test_clean_str_and_pick_name_ignore_nan() -> None:
    assert clean_str(float("nan")) is None
    assert clean_str("   ") is None
    assert clean_str("Spring Canyon Park") == "Spring Canyon Park"

    poly = box(0.0, 0.0, 50.0, 50.0)
    # pandas can pass float("nan") for NULL strings; must not become "nan"
    name = _pick_name(poly, [("id-1", float("nan"), "grass", None, 2500.0)], None, [], None, [])  # type: ignore[list-item]
    assert name == "Unnamed open space"


def test_geometry_edge_cases_and_spot_id_with_point() -> None:
    assert extract_polygons(GeometryCollection()) == []
    assert extract_polygons(LineString([(0, 0), (10, 10)])) == []

    # Self-intersecting bowtie polygon is repaired via make_valid
    bowtie = Polygon([(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)])
    assert not bowtie.is_valid
    assert len(extract_polygons(bowtie)) == 2

    park = box(0.0, 0.0, 50.0, 50.0)
    assert subtract_obstacles(park, []) == park
    assert subtract_obstacles(park, [GeometryCollection()]) == park
    assert subtract_obstacles(park, [box(-10.0, -10.0, 60.0, 60.0)]).is_empty

    assert find_launch_points(GeometryCollection()) == []
    # Tiny polygon skipped by area pre-filter
    assert find_launch_points(box(0.0, 0.0, 5.0, 5.0)) == []

    id_without_pt = make_spot_id(["id-1"], 0)
    id_with_pt = make_spot_id(["id-1"], 0, Point(100.2, 200.4))
    assert id_with_pt != id_without_pt


def test_buffer_obstacles_covers_all_obstacle_classes() -> None:
    avoid = gpd.GeoDataFrame(
        {"cls": ["playground", "residential"]},
        geometry=[box(0, 0, 5, 5), box(50, 50, 60, 60)],
        crs=METRIC_CRS,
    )
    buildings = gpd.GeoDataFrame(geometry=[box(10, 10, 20, 20)], crs=METRIC_CRS)
    trees = gpd.GeoDataFrame(
        geometry=[Point(30, 30), box(40, 40, 45, 45)],
        crs=METRIC_CRS,
    )
    power = gpd.GeoDataFrame(
        {"subtype": ["communication", "power", "power"], "cls": ["tower", "power_line", "pole"]},
        geometry=[
            Point(0, 100),
            LineString([(0, 120), (20, 120)]),
            Point(30, 120),
        ],
        crs=METRIC_CRS,
    )
    roads = gpd.GeoDataFrame(
        {"subtype": ["rail", "road", "road"], "cls": ["rail", "footway", "residential"]},
        geometry=[
            LineString([(0, 200), (20, 200)]),
            LineString([(0, 220), (20, 220)]),
            LineString([(0, 240), (20, 240)]),
        ],
        crs=METRIC_CRS,
    )
    water = gpd.GeoDataFrame(geometry=[box(80, 80, 90, 90)], crs=METRIC_CRS)

    buffered = buffer_obstacles(avoid, buildings, trees, power, roads, water)
    assert len(buffered) == 12
    # Communication tower gets 50 m buffer -> area ~ pi * 50^2 (~7854 m2)
    assert any(geom.area > 7000 for geom in buffered)
