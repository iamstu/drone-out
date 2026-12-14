"""Build candidate open areas, subtract obstacles, and find launch circles (Milestone M2).

Orchestrates DuckDB loading, public-recreation filtering, naming, and persistence of
`spots_geom`, `spots_dropped`, and `candidates_preview.geojson`. Pure metric geometry
helpers live in `droneout.candidates_geom`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import duckdb
import geopandas as gpd
from shapely import STRtree, maximum_inscribed_circle, unary_union
from shapely.geometry import Point, Polygon, mapping
from shapely.geometry.base import BaseGeometry

from droneout.candidates_geom import (
    buffer_obstacles,
    extract_polygons,
    find_launch_points,
    make_spot_id,
    subtract_obstacles,
)
from droneout.config import EXPORT_CRS, LOG_FORMAT, METRIC_CRS, MIN_CLEAR_RADIUS_M, WORK_DIR
from droneout.db import clean_str, connect, read_gdf_metric, table_exists

log = logging.getLogger(__name__)

PREVIEW_GEOJSON_PATH = WORK_DIR / "candidates_preview.geojson"
PUBLIC_REC_CLASSES = frozenset({"park", "pitch", "recreation_ground"})


class CandidateMeta(NamedTuple):
    """Source metadata attached to each candidate recreation polygon."""

    source_id: str
    name: str | None
    cls: str
    surface: str | None
    area_m2: float


@dataclass(frozen=True)
class SpotRow:
    """Accepted launch spot ready for DuckDB persistence and preview GeoJSON export."""

    spot_id: str
    name: str
    clear_radius_m: float
    open_area_m2: float
    dominant_class: str
    surface: str | None
    source_ids: str
    launch_geom: Point
    circle_geom: Polygon
    open_geom: BaseGeometry


@dataclass(frozen=True)
class DroppedRow:
    """Rejected candidate area recorded in `spots_dropped` for validation diagnostics."""

    name: str
    clear_radius_m: float
    reason: str
    source_ids: str
    geometry: BaseGeometry


def _nearest_label(
    poly: Polygon, tree: STRtree | None, labels: list[str], max_dist_m: float
) -> str | None:
    if tree is None or not labels:
        return None
    idx = tree.nearest(poly)
    if idx is None or poly.distance(tree.geometries[idx]) > max_dist_m:
        return None
    return labels[int(idx)]


def _pick_name(
    poly: Polygon,
    member_rows: Sequence[CandidateMeta | tuple[str, str | None, str, str | None, float]],
    park_tree: STRtree | None,
    park_names_list: list[str],
    road_tree: STRtree | None,
    road_names_list: list[str],
) -> str:
    """Resolve a human-readable name for a dissolved candidate area."""
    members = [
        row if isinstance(row, CandidateMeta) else CandidateMeta(*row) for row in member_rows
    ]
    named = [item for item in members if clean_str(item.name) is not None]
    if named:
        named.sort(key=lambda item: (item.cls == "park", item.area_m2), reverse=True)
        return clean_str(named[0].name) or "Unnamed open space"

    park_name = _nearest_label(poly, park_tree, park_names_list, 50.0)
    if park_name:
        return park_name
    road_name = _nearest_label(poly, road_tree, road_names_list, 250.0)
    if road_name:
        return f"Unnamed open space near {road_name}"
    return "Unnamed open space"


def _select_public_recreation_polygons(
    candidates_gdf: gpd.GeoDataFrame,
) -> tuple[list[Polygon], list[CandidateMeta]]:
    """Keep public recreation cores plus managed lawns directly touching them."""
    recreation_items: list[tuple[Polygon, CandidateMeta]] = []
    grass_items: list[tuple[Polygon, CandidateMeta]] = []

    for row in candidates_gdf.itertuples(index=False):
        land_class = clean_str(row.cls) or ""
        for poly in extract_polygons(row.geometry):
            meta = CandidateMeta(
                row.id, clean_str(row.name), land_class, clean_str(row.surface), poly.area
            )
            if land_class in PUBLIC_REC_CLASSES:
                recreation_items.append((poly, meta))
            elif land_class == "grass":
                grass_items.append((poly, meta))

    recreation_index = STRtree([poly for poly, _ in recreation_items]) if recreation_items else None
    adjacent_grass = (
        [
            item
            for item in grass_items
            if recreation_index is not None
            and len(recreation_index.query(item[0], predicate="intersects")) > 0
        ]
        if grass_items
        else []
    )
    selected = recreation_items + adjacent_grass
    log.info(
        "Dissolving %d public recreation polygons (%d core + %d adjacent lawns)...",
        len(selected),
        len(recreation_items),
        len(adjacent_grass),
    )
    return [poly for poly, _ in selected], [meta for _, meta in selected]


def _to_wgs84(geoms: list[BaseGeometry]) -> gpd.GeoSeries:
    return gpd.GeoSeries(geoms, crs=METRIC_CRS).to_crs(EXPORT_CRS)


def _write_preview_geojson(
    spot_rows: list[SpotRow],
    launch_wgs84: gpd.GeoSeries,
    circle_wgs84: gpd.GeoSeries,
) -> None:
    features = []
    for idx, spot in enumerate(spot_rows):
        base_props = {
            "spot_id": spot.spot_id,
            "name": spot.name,
            "clear_radius_m": spot.clear_radius_m,
            "open_area_m2": spot.open_area_m2,
            "dominant_class": spot.dominant_class,
            "surface": spot.surface,
        }
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(launch_wgs84.iloc[idx]),
                "properties": {**base_props, "feature_kind": "launch_point"},
            }
        )
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(circle_wgs84.iloc[idx]),
                "properties": {**base_props, "feature_kind": "clear_circle"},
            }
        )
    PREVIEW_GEOJSON_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": features}))


def _persist_results(
    connection: duckdb.DuckDBPyConnection,
    spot_rows: list[SpotRow],
    dropped_rows: list[DroppedRow],
) -> None:
    launch_wgs84 = _to_wgs84([spot.launch_geom for spot in spot_rows])
    circle_wgs84 = _to_wgs84([spot.circle_geom for spot in spot_rows])
    open_wgs84 = _to_wgs84([spot.open_geom for spot in spot_rows])

    connection.execute("DROP TABLE IF EXISTS spots_geom")
    connection.execute(
        """
        CREATE TABLE spots_geom (
            spot_id VARCHAR, name VARCHAR, clear_radius_m DOUBLE, open_area_m2 DOUBLE,
            dominant_class VARCHAR, surface VARCHAR, source_ids VARCHAR,
            launch_geom GEOMETRY, circle_geom GEOMETRY, open_geom GEOMETRY
        )
        """
    )
    connection.executemany(
        """
        INSERT INTO spots_geom VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ST_SetCRS(ST_GeomFromWKB(?), 'OGC:CRS84'),
            ST_SetCRS(ST_GeomFromWKB(?), 'OGC:CRS84'),
            ST_SetCRS(ST_GeomFromWKB(?), 'OGC:CRS84')
        )
        """,
        [
            (
                spot.spot_id,
                spot.name,
                spot.clear_radius_m,
                spot.open_area_m2,
                spot.dominant_class,
                spot.surface,
                spot.source_ids,
                launch_wgs84.iloc[idx].wkb,
                circle_wgs84.iloc[idx].wkb,
                open_wgs84.iloc[idx].wkb,
            )
            for idx, spot in enumerate(spot_rows)
        ],
    )

    connection.execute("DROP TABLE IF EXISTS spots_dropped")
    connection.execute(
        """
        CREATE TABLE spots_dropped (
            name VARCHAR, clear_radius_m DOUBLE, reason VARCHAR,
            source_ids VARCHAR, geom GEOMETRY
        )
        """
    )
    if dropped_rows:
        drop_wgs84 = _to_wgs84([item.geometry for item in dropped_rows])
        connection.executemany(
            "INSERT INTO spots_dropped VALUES "
            "(?, ?, ?, ?, ST_SetCRS(ST_GeomFromWKB(?), 'OGC:CRS84'))",
            [
                (
                    item.name,
                    item.clear_radius_m,
                    item.reason,
                    item.source_ids,
                    drop_wgs84.iloc[idx].wkb,
                )
                for idx, item in enumerate(dropped_rows)
            ],
        )

    _write_preview_geojson(spot_rows, launch_wgs84, circle_wgs84)


def build_candidates() -> dict[str, int | float]:
    """Run candidate dissolve, obstacle subtraction, and launch-circle discovery."""
    with connect(load_httpfs=False) as connection:
        log.info("Loading M1 tables from DuckDB into %s...", METRIC_CRS)
        # Clip candidates to working_area so edge-crossing parks stay within obstacle/DEM bounds
        candidate_query = (
            "SELECT c.id, c.name, c.subtype, c.class AS cls, c.surface, "
            "ST_AsWKB(ST_Intersection(c.geometry, wa.geometry)) AS geometry "
            "FROM candidates_raw c, working_area wa "
            "WHERE ST_Intersects(c.geometry, wa.geometry)"
            if table_exists(connection, "working_area")
            else "SELECT id, name, subtype, class AS cls, surface, ST_AsWKB(geometry) AS geometry "
            "FROM candidates_raw"
        )
        candidates_gdf = read_gdf_metric(connection, candidate_query)
        avoid_areas_gdf = read_gdf_metric(
            connection,
            "SELECT id, name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry "
            "FROM avoid_areas",
        )
        buildings_gdf = read_gdf_metric(
            connection, "SELECT ST_AsWKB(geometry) AS geometry FROM buildings"
        )
        trees_gdf = read_gdf_metric(
            connection, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM trees"
        )
        power_gdf = read_gdf_metric(
            connection, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM power"
        )
        roads_gdf = read_gdf_metric(
            connection,
            "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM roads",
        )
        water_gdf = read_gdf_metric(connection, "SELECT ST_AsWKB(geometry) AS geometry FROM water")
        park_places_gdf = read_gdf_metric(
            connection,
            "SELECT name, ST_AsWKB(geometry) AS geometry FROM park_names WHERE name IS NOT NULL",
        )

        candidate_polygons, candidate_meta = _select_public_recreation_polygons(candidates_gdf)
        dissolved_polys = extract_polygons(unary_union(candidate_polygons))
        log.info("  -> %d connected candidate areas", len(dissolved_polys))

        log.info("Buffering obstacles and building spatial index...")
        obstacles = buffer_obstacles(
            avoid_areas_gdf, buildings_gdf, trees_gdf, power_gdf, roads_gdf, water_gdf
        )
        obstacle_index = STRtree(obstacles)
        candidate_index = STRtree(candidate_polygons)

        park_names_list = [str(name) for name in park_places_gdf["name"].tolist()]
        park_tree = STRtree(park_places_gdf.geometry.tolist()) if len(park_places_gdf) > 0 else None
        named_roads = roads_gdf[roads_gdf["name"].notna()]
        road_names_list = [str(name) for name in named_roads["name"].tolist()]
        road_tree = STRtree(named_roads.geometry.tolist()) if len(named_roads) > 0 else None

        spot_rows: list[SpotRow] = []
        dropped_rows: list[DroppedRow] = []

        for poly in dissolved_polys:
            members = [
                candidate_meta[int(idx)]
                for idx in candidate_index.query(poly, predicate="intersects")
            ]
            source_ids = sorted({member.source_id for member in members})
            if not source_ids:
                continue

            name = _pick_name(poly, members, park_tree, park_names_list, road_tree, road_names_list)
            members_by_area = sorted(members, key=lambda member: member.area_m2, reverse=True)
            dominant_class = members_by_area[0].cls
            surfaces = [clean_str(member.surface) for member in members_by_area]
            surface = next((item for item in surfaces if item is not None), None)

            nearby_obstacles = [
                obstacles[int(idx)] for idx in obstacle_index.query(poly, predicate="intersects")
            ]
            open_geom = subtract_obstacles(poly, nearby_obstacles)
            if open_geom.is_empty:
                dropped_rows.append(
                    DroppedRow(name, 0.0, "fully_obstructed", json.dumps(source_ids), poly.centroid)
                )
                continue

            found = find_launch_points(open_geom)
            if not found:
                max_radius = max(
                    (
                        float(maximum_inscribed_circle(part, tolerance=1.0).length)
                        for part in extract_polygons(open_geom)
                    ),
                    default=0.0,
                )
                dropped_rows.append(
                    DroppedRow(
                        name=name,
                        clear_radius_m=round(max_radius, 1),
                        reason=f"clear_radius_lt_{int(MIN_CLEAR_RADIUS_M)}m",
                        source_ids=json.dumps(source_ids),
                        geometry=open_geom.representative_point(),
                    )
                )
                continue

            for idx, spot in enumerate(found):
                spot_rows.append(
                    SpotRow(
                        spot_id=make_spot_id(source_ids, idx, spot.launch_point),
                        name=name,
                        clear_radius_m=spot.clear_radius_m,
                        open_area_m2=spot.open_area_m2,
                        dominant_class=dominant_class,
                        surface=surface,
                        source_ids=json.dumps(source_ids),
                        launch_geom=spot.launch_point,
                        circle_geom=spot.clear_circle,
                        open_geom=spot.open_geom,
                    )
                )

        if not spot_rows:
            raise RuntimeError("Candidate pipeline produced 0 launch spots")

        _persist_results(connection, spot_rows, dropped_rows)
        summary: dict[str, int | float] = {
            "dissolved_areas": len(dissolved_polys),
            "launch_spots": len(spot_rows),
            "dropped_areas": len(dropped_rows),
            "max_clear_radius_m": max(spot.clear_radius_m for spot in spot_rows),
        }
        log.info("Candidates complete: %s", summary)
        log.info("Visual preview written to %s", PREVIEW_GEOJSON_PATH)
        return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    build_candidates()


if __name__ == "__main__":
    main()
