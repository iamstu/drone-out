"""Pure metric-CRS geometry helpers for candidate obstacle subtraction and launch circles."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

import geopandas as gpd
from shapely import make_valid, maximum_inscribed_circle, unary_union
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry

from droneout.config import (
    CITY_ID_PREFIX,
    MAX_SPOTS_PER_POLYGON,
    MIN_CLEAR_RADIUS_M,
    MULTI_SPOT_AREA_THRESHOLD_M2,
    OBSTACLE_BUFFERS_M,
)

MAJOR_ROAD_CLASSES = frozenset({"motorway", "trunk", "primary", "secondary"})
FOOTWAY_ROAD_CLASSES = frozenset(
    {"footway", "path", "cycleway", "steps", "pedestrian", "bridleway"}
)
POWER_LINE_CLASSES = frozenset({"power_line", "minor_line", "cable"})
COMM_TOWER_CLASSES = frozenset({"communication_tower", "mobile_phone_tower"})


@dataclass(frozen=True)
class LaunchSpotGeom:
    """Metric-CRS launch geometry from maximum_inscribed_circle; persisted to spots_geom."""

    launch_point: Point  # Circle center (recommended takeoff/landing coordinate)
    clear_radius_m: float  # Radius to nearest buffered obstacle in meters
    clear_circle: Polygon  # Buffered clear circle used for neighbor checks & UI overlay
    open_area_m2: float  # Total unobstructed area of the parent dissolved polygon
    open_geom: BaseGeometry  # Unobstructed polygon piece containing this launch point


def extract_polygons(geom: BaseGeometry) -> list[Polygon]:
    """Return all non-empty valid Polygon parts from any Shapely geometry."""
    if geom is None or geom.is_empty:
        return []
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        return [geom] if not geom.is_empty and geom.area > 0 else []
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        out: list[Polygon] = []
        for part in geom.geoms:
            out.extend(extract_polygons(part))
        return out
    return []


def subtract_obstacles(
    candidate: BaseGeometry,
    obstacles: list[BaseGeometry],
) -> BaseGeometry:
    """Subtract a list of already-buffered obstacle geometries from a candidate polygon."""
    if not obstacles or candidate.is_empty:
        return candidate
    obstacle_union = unary_union(obstacles)
    if obstacle_union.is_empty:
        return candidate
    diff = candidate.difference(obstacle_union)
    polys = extract_polygons(diff)
    if not polys:
        return GeometryCollection()
    return unary_union(polys)


def find_launch_points(
    open_geom: BaseGeometry,
    *,
    min_radius_m: float = MIN_CLEAR_RADIUS_M,
    multi_spot_area_m2: float = MULTI_SPOT_AREA_THRESHOLD_M2,
    max_spots: int = MAX_SPOTS_PER_POLYGON,
    tolerance_m: float = 1.0,
) -> list[LaunchSpotGeom]:
    """Find 1..max_spots launch circles inside `open_geom` using maximum inscribed circles."""
    polys = extract_polygons(open_geom)
    if not polys:
        return []

    total_open_area = sum(polygon.area for polygon in polys)
    target_spots = max_spots if total_open_area > multi_spot_area_m2 else 1
    remaining: BaseGeometry = unary_union(polys)
    spots: list[LaunchSpotGeom] = []

    for _ in range(target_spots):
        remaining_polygons = extract_polygons(remaining)
        if not remaining_polygons:
            break

        best_center: Point | None = None
        best_radius = 0.0
        best_poly: Polygon | None = None

        for poly in remaining_polygons:
            if poly.area < math.pi * (min_radius_m**2) * 0.5:
                continue
            line = maximum_inscribed_circle(poly, tolerance=tolerance_m)
            if line.is_empty or len(line.coords) < 2:
                continue
            radius = float(line.length)
            if radius > best_radius:
                best_radius = radius
                best_center = Point(line.coords[0])
                best_poly = poly

        if best_center is None or best_poly is None or best_radius < min_radius_m:
            break

        circle = best_center.buffer(best_radius)
        spots.append(
            LaunchSpotGeom(
                launch_point=best_center,
                clear_radius_m=round(best_radius, 1),
                clear_circle=circle,
                open_area_m2=round(total_open_area, 1),
                open_geom=best_poly,
            )
        )
        # Mask out 2x clear radius so multi-spot parks spread launch sites apart
        remaining = remaining.difference(best_center.buffer(2.0 * best_radius))

    return spots


def make_spot_id(
    source_ids: list[str],
    launch_index: int,
    launch_point: Point | None = None,
    id_prefix: str = CITY_ID_PREFIX,
) -> str:
    """Create a stable, deterministic, unique spot ID."""
    parts = [",".join(sorted(set(source_ids))), str(launch_index)]
    if launch_point is not None:
        parts.append(f"{round(launch_point.x)},{round(launch_point.y)}")
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:10]
    return f"{id_prefix}-{digest}"


def _power_buffer_m(subtype: object, power_class: object) -> float:
    if subtype == "communication" or power_class in COMM_TOWER_CLASSES:
        return OBSTACLE_BUFFERS_M["comm_tower"]
    if power_class in POWER_LINE_CLASSES:
        return OBSTACLE_BUFFERS_M["power_line"]
    return OBSTACLE_BUFFERS_M["power_tower"]


def _road_buffer_m(subtype: object, road_class: object) -> float:
    if subtype == "rail" or road_class in MAJOR_ROAD_CLASSES:
        return OBSTACLE_BUFFERS_M["major_road"]
    if road_class in FOOTWAY_ROAD_CLASSES:
        return OBSTACLE_BUFFERS_M["footway"]
    return OBSTACLE_BUFFERS_M["minor_road"]


def _tree_buffer_m(geom: BaseGeometry) -> float:
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return OBSTACLE_BUFFERS_M["forest_area"]
    return OBSTACLE_BUFFERS_M["tree_point"]


def buffer_obstacles(
    avoid_areas_gdf: gpd.GeoDataFrame,
    buildings_gdf: gpd.GeoDataFrame,
    trees_gdf: gpd.GeoDataFrame,
    power_gdf: gpd.GeoDataFrame,
    roads_gdf: gpd.GeoDataFrame,
    water_gdf: gpd.GeoDataFrame,
) -> list[BaseGeometry]:
    """Return buffered obstacle geometries in metric CRS."""
    playground_buffer_m = OBSTACLE_BUFFERS_M["playground"]
    obstacles: list[BaseGeometry] = [
        row.geometry.buffer(playground_buffer_m) if row.cls == "playground" else row.geometry
        for row in avoid_areas_gdf.itertuples(index=False)
        if row.geometry is not None and not row.geometry.is_empty
    ]
    if len(buildings_gdf) > 0:
        obstacles.extend(buildings_gdf.geometry.buffer(OBSTACLE_BUFFERS_M["building"]).tolist())
    obstacles.extend(
        row.geometry.buffer(_tree_buffer_m(row.geometry))
        for row in trees_gdf.itertuples(index=False)
        if row.geometry is not None and not row.geometry.is_empty
    )
    obstacles.extend(
        row.geometry.buffer(_power_buffer_m(row.subtype, row.cls))
        for row in power_gdf.itertuples(index=False)
        if row.geometry is not None and not row.geometry.is_empty
    )
    obstacles.extend(
        row.geometry.buffer(_road_buffer_m(row.subtype, row.cls))
        for row in roads_gdf.itertuples(index=False)
        if row.geometry is not None and not row.geometry.is_empty
    )
    if len(water_gdf) > 0:
        obstacles.extend(water_gdf.geometry.buffer(OBSTACLE_BUFFERS_M["water"]).tolist())
    return [geom for geom in obstacles if geom is not None and not geom.is_empty]
