"""Build candidate open areas, subtract obstacles, and find launch circles (Milestone M2).

All geometry math (dissolve, obstacle buffering, differencing, and maximum inscribed circle)
runs in metric CRS (`EPSG:32613`). Results are stored in DuckDB (`spots_geom`, `spots_dropped`)
and written to `pipeline/data/work/candidates_preview.geojson` for visual inspection.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass

import geopandas as gpd
from shapely import STRtree, make_valid, maximum_inscribed_circle, unary_union, wkb
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon, mapping
from shapely.geometry.base import BaseGeometry

from droneout.config import (
    EXPORT_CRS,
    MAX_SPOTS_PER_POLYGON,
    METRIC_CRS,
    MIN_CLEAR_RADIUS_M,
    MULTI_SPOT_AREA_THRESHOLD_M2,
    OBSTACLE_BUFFERS_M,
    WORK_DIR,
)
from droneout.db import connect

log = logging.getLogger(__name__)

PREVIEW_GEOJSON_PATH = WORK_DIR / "candidates_preview.geojson"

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
    clear_circle: Polygon  # Buffered clear circle used for neighbor proximity checks & UI overlay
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

    total_open_area = sum(p.area for p in polys)
    target_spots = max_spots if total_open_area > multi_spot_area_m2 else 1
    remaining: BaseGeometry = unary_union(polys)
    spots: list[LaunchSpotGeom] = []

    for _ in range(target_spots):
        rem_polys = extract_polygons(remaining)
        if not rem_polys:
            break

        best_center: Point | None = None
        best_radius = 0.0
        best_poly: Polygon | None = None

        for poly in rem_polys:
            # Skip slivers whose area can't possibly contain a circle of min_radius_m
            if poly.area < 3.14 * (min_radius_m**2) * 0.5:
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

        # Mask out 2x clear radius around this launch point before searching for another
        remaining = remaining.difference(best_center.buffer(2.0 * best_radius))

    return spots


def make_spot_id(
    source_ids: list[str],
    launch_index: int,
    launch_point: Point | None = None,
) -> str:
    """Create a stable, deterministic, unique spot ID."""
    parts = [",".join(sorted(set(source_ids))), str(launch_index)]
    if launch_point is not None:
        parts.append(f"{round(launch_point.x)},{round(launch_point.y)}")
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:10]
    return f"foco-{digest}"


def _read_table_metric(con, query: str, geom_col: str = "geometry") -> gpd.GeoDataFrame:
    """Load a DuckDB table with WKB geometry and project it to METRIC_CRS."""
    cur = con.execute(query)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if not rows:
        return gpd.GeoDataFrame(columns=cols, geometry=geom_col, crs=METRIC_CRS)

    geom_idx = cols.index(geom_col)
    records = []
    geoms = []
    for row in rows:
        geoms.append(wkb.loads(bytes(row[geom_idx])))
        rec = {c: row[i] for i, c in enumerate(cols) if i != geom_idx}
        records.append(rec)

    gdf = gpd.GeoDataFrame(records, geometry=geoms, crs=EXPORT_CRS)
    return gdf.to_crs(METRIC_CRS)


def _buffer_obstacles(
    avoid_gdf: gpd.GeoDataFrame,
    bldg_gdf: gpd.GeoDataFrame,
    tree_gdf: gpd.GeoDataFrame,
    power_gdf: gpd.GeoDataFrame,
    road_gdf: gpd.GeoDataFrame,
    water_gdf: gpd.GeoDataFrame,
) -> list[BaseGeometry]:
    """Return buffered obstacle geometries in metric CRS."""
    obstacles: list[BaseGeometry] = []

    # Avoid areas (playgrounds get an extra buffer; others subtracted directly)
    pg_buf = OBSTACLE_BUFFERS_M["playground"]
    for row in avoid_gdf.itertuples(index=False):
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        obstacles.append(geom.buffer(pg_buf) if row.cls == "playground" else geom)

    # Buildings
    b_buf = OBSTACLE_BUFFERS_M["building"]
    if len(bldg_gdf) > 0:
        obstacles.extend(bldg_gdf.geometry.buffer(b_buf).tolist())

    # Trees & forests
    tp_buf = OBSTACLE_BUFFERS_M["tree_point"]
    fa_buf = OBSTACLE_BUFFERS_M["forest_area"]
    for row in tree_gdf.itertuples(index=False):
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        if geom.geom_type in ("Polygon", "MultiPolygon"):
            obstacles.append(geom.buffer(fa_buf))
        else:
            obstacles.append(geom.buffer(tp_buf))

    # Power & communication infrastructure
    pl_buf = OBSTACLE_BUFFERS_M["power_line"]
    pt_buf = OBSTACLE_BUFFERS_M["power_tower"]
    ct_buf = OBSTACLE_BUFFERS_M["comm_tower"]
    for row in power_gdf.itertuples(index=False):
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        if row.subtype == "communication" or row.cls in COMM_TOWER_CLASSES:
            obstacles.append(geom.buffer(ct_buf))
        elif row.cls in POWER_LINE_CLASSES:
            obstacles.append(geom.buffer(pl_buf))
        else:
            obstacles.append(geom.buffer(pt_buf))

    # Roads & rail
    maj_buf = OBSTACLE_BUFFERS_M["major_road"]
    min_buf = OBSTACLE_BUFFERS_M["minor_road"]
    fw_buf = OBSTACLE_BUFFERS_M["footway"]
    for row in road_gdf.itertuples(index=False):
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        if row.subtype == "rail" or row.cls in MAJOR_ROAD_CLASSES:
            obstacles.append(geom.buffer(maj_buf))
        elif row.cls in FOOTWAY_ROAD_CLASSES:
            obstacles.append(geom.buffer(fw_buf))
        else:
            obstacles.append(geom.buffer(min_buf))

    # Water
    w_buf = OBSTACLE_BUFFERS_M["water"]
    if len(water_gdf) > 0:
        obstacles.extend(water_gdf.geometry.buffer(w_buf).tolist())

    return [g for g in obstacles if g is not None and not g.is_empty]


def _clean_str(val: object) -> str | None:
    """Normalize DuckDB/pandas string values, turning None/NaN/blank into None."""
    if not isinstance(val, str):
        return None
    stripped = val.strip()
    return stripped if stripped else None


def _pick_name(
    poly: Polygon,
    member_rows: list[tuple[str, str | None, str, str | None, float]],
    park_tree: STRtree | None,
    park_names_list: list[str],
    road_tree: STRtree | None,
    road_names_list: list[str],
) -> str:
    """Resolve a human-readable name for a dissolved candidate area."""
    # 1. Named contributing land_use polygon (prefer class == 'park', then largest area)
    named = [r for r in member_rows if _clean_str(r[1]) is not None]
    if named:
        named.sort(key=lambda r: (r[2] == "park", r[4]), reverse=True)
        return _clean_str(named[0][1]) or "Unnamed open space"

    # 2. Nearest Overture park place within 50 m
    if park_tree is not None and park_names_list:
        idx = park_tree.nearest(poly)
        if idx is not None and poly.distance(park_tree.geometries[idx]) <= 50.0:
            return park_names_list[int(idx)]

    # 3. Nearest named road within 250 m
    if road_tree is not None and road_names_list:
        idx = road_tree.nearest(poly)
        if idx is not None and poly.distance(road_tree.geometries[idx]) <= 250.0:
            return f"Unnamed open space near {road_names_list[int(idx)]}"

    return "Unnamed open space"


def build_candidates() -> dict[str, int]:
    """Run candidate dissolve, obstacle subtraction, and launch-circle discovery."""
    con = connect(load_httpfs=False)
    try:
        log.info("Loading M1 tables from DuckDB into %s...", METRIC_CRS)
        cand_gdf = _read_table_metric(
            con,
            "SELECT id, name, subtype, class AS cls, surface, ST_AsWKB(geometry) AS geometry "
            "FROM candidates_raw",
        )
        avoid_gdf = _read_table_metric(
            con,
            "SELECT id, name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry "
            "FROM avoid_areas",
        )
        bldg_gdf = _read_table_metric(con, "SELECT ST_AsWKB(geometry) AS geometry FROM buildings")
        tree_gdf = _read_table_metric(
            con, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM trees"
        )
        power_gdf = _read_table_metric(
            con, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM power"
        )
        road_gdf = _read_table_metric(
            con,
            "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM roads",
        )
        water_gdf = _read_table_metric(con, "SELECT ST_AsWKB(geometry) AS geometry FROM water")
        park_places_gdf = _read_table_metric(
            con,
            "SELECT name, ST_AsWKB(geometry) AS geometry FROM park_names WHERE name IS NOT NULL",
        )

        # Keep genuine public recreation land (parks, athletic pitches, rec grounds).
        # Exclude agricultural meadows (typically private pasture) and standalone
        # managed/grass parcels (HOA lawns, roadside strips, corporate campuses),
        # while retaining managed/grass polygons that directly touch a park/pitch/rec ground.
        rec_classes = {"park", "pitch", "recreation_ground"}
        rec_polys: list[Polygon] = []
        rec_meta: list[tuple[str, str | None, str, str | None, float]] = []
        grass_polys: list[Polygon] = []
        grass_meta: list[tuple[str, str | None, str, str | None, float]] = []
        for row in cand_gdf.itertuples(index=False):
            cls = _clean_str(row.cls) or ""
            for p in extract_polygons(row.geometry):
                meta = (row.id, _clean_str(row.name), cls, _clean_str(row.surface), p.area)
                if cls in rec_classes:
                    rec_polys.append(p)
                    rec_meta.append(meta)
                elif cls == "grass":
                    grass_polys.append(p)
                    grass_meta.append(meta)

        cand_polys = list(rec_polys)
        cand_meta = list(rec_meta)
        if rec_polys and grass_polys:
            rec_tree = STRtree(rec_polys)
            for gp, gm in zip(grass_polys, grass_meta, strict=True):
                if len(rec_tree.query(gp, predicate="intersects")) > 0:
                    cand_polys.append(gp)
                    cand_meta.append(gm)

        log.info(
            "Dissolving %d public recreation polygons (%d core + %d adjacent lawns)...",
            len(cand_polys),
            len(rec_polys),
            len(cand_polys) - len(rec_polys),
        )
        dissolved_polys = extract_polygons(unary_union(cand_polys))
        log.info("  -> %d connected candidate areas", len(dissolved_polys))

        log.info("Buffering obstacles and building spatial index...")
        obstacles = _buffer_obstacles(avoid_gdf, bldg_gdf, tree_gdf, power_gdf, road_gdf, water_gdf)
        obs_tree = STRtree(obstacles)
        cand_tree = STRtree(cand_polys)

        park_names_list = [str(n) for n in park_places_gdf["name"].tolist()]
        park_tree = STRtree(park_places_gdf.geometry.tolist()) if len(park_places_gdf) > 0 else None

        named_roads = road_gdf[road_gdf["name"].notna()]
        road_names_list = [str(n) for n in named_roads["name"].tolist()]
        road_tree = STRtree(named_roads.geometry.tolist()) if len(named_roads) > 0 else None

        spot_rows: list[dict] = []
        dropped_rows: list[dict] = []

        for poly in dissolved_polys:
            # Find contributing raw candidate rows
            cand_idxs = cand_tree.query(poly, predicate="intersects")
            members = [cand_meta[int(i)] for i in cand_idxs]
            source_ids = sorted({m[0] for m in members})
            if not source_ids:
                continue

            name = _pick_name(poly, members, park_tree, park_names_list, road_tree, road_names_list)
            # Dominant class and surface from largest contributing polygons
            members_by_area = sorted(members, key=lambda m: m[4], reverse=True)
            dominant_class = members_by_area[0][2]
            surfaces = [_clean_str(m[3]) for m in members_by_area if _clean_str(m[3])]
            surface = surfaces[0] if surfaces else None

            # Subtract intersecting obstacles only
            obs_idxs = obs_tree.query(poly, predicate="intersects")
            local_obs = [obstacles[int(i)] for i in obs_idxs]
            open_geom = subtract_obstacles(poly, local_obs)

            if open_geom.is_empty:
                dropped_rows.append(
                    {
                        "name": name,
                        "clear_radius_m": 0.0,
                        "reason": "fully_obstructed",
                        "source_ids": json.dumps(source_ids),
                        "geometry": poly.centroid,
                    }
                )
                continue

            found = find_launch_points(open_geom)
            if not found:
                # Compute actual max radius for debugging
                rem_polys = extract_polygons(open_geom)
                max_r = 0.0
                for rp in rem_polys:
                    line = maximum_inscribed_circle(rp, tolerance=1.0)
                    if not line.is_empty:
                        max_r = max(max_r, float(line.length))
                dropped_rows.append(
                    {
                        "name": name,
                        "clear_radius_m": round(max_r, 1),
                        "reason": f"clear_radius_lt_{int(MIN_CLEAR_RADIUS_M)}m",
                        "source_ids": json.dumps(source_ids),
                        "geometry": open_geom.representative_point(),
                    }
                )
                continue

            for idx, sp in enumerate(found):
                spot_rows.append(
                    {
                        "spot_id": make_spot_id(source_ids, idx, sp.launch_point),
                        "name": name,
                        "clear_radius_m": sp.clear_radius_m,
                        "open_area_m2": sp.open_area_m2,
                        "dominant_class": dominant_class,
                        "surface": surface,
                        "source_ids": json.dumps(source_ids),
                        "launch_geom": sp.launch_point,
                        "circle_geom": sp.clear_circle,
                        "open_geom": sp.open_geom,
                    }
                )

        if not spot_rows:
            raise RuntimeError("Candidate pipeline produced 0 launch spots")

        # Reproject geometries back to WGS84 and store in DuckDB
        launch_wgs84 = gpd.GeoSeries([r["launch_geom"] for r in spot_rows], crs=METRIC_CRS).to_crs(
            EXPORT_CRS
        )
        circle_wgs84 = gpd.GeoSeries([r["circle_geom"] for r in spot_rows], crs=METRIC_CRS).to_crs(
            EXPORT_CRS
        )
        open_wgs84 = gpd.GeoSeries([r["open_geom"] for r in spot_rows], crs=METRIC_CRS).to_crs(
            EXPORT_CRS
        )

        con.execute("DROP TABLE IF EXISTS spots_geom")
        con.execute(
            """
            CREATE TABLE spots_geom (
                spot_id VARCHAR,
                name VARCHAR,
                clear_radius_m DOUBLE,
                open_area_m2 DOUBLE,
                dominant_class VARCHAR,
                surface VARCHAR,
                source_ids VARCHAR,
                launch_geom GEOMETRY,
                circle_geom GEOMETRY,
                open_geom GEOMETRY
            )
            """
        )
        con.executemany(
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
                    r["spot_id"],
                    r["name"],
                    r["clear_radius_m"],
                    r["open_area_m2"],
                    r["dominant_class"],
                    r["surface"],
                    r["source_ids"],
                    launch_wgs84.iloc[i].wkb,
                    circle_wgs84.iloc[i].wkb,
                    open_wgs84.iloc[i].wkb,
                )
                for i, r in enumerate(spot_rows)
            ],
        )

        con.execute("DROP TABLE IF EXISTS spots_dropped")
        con.execute(
            """
            CREATE TABLE spots_dropped (
                name VARCHAR,
                clear_radius_m DOUBLE,
                reason VARCHAR,
                source_ids VARCHAR,
                geom GEOMETRY
            )
            """
        )
        if dropped_rows:
            drop_wgs84 = gpd.GeoSeries(
                [r["geometry"] for r in dropped_rows], crs=METRIC_CRS
            ).to_crs(EXPORT_CRS)
            con.executemany(
                """
                INSERT INTO spots_dropped VALUES (
                    ?, ?, ?, ?, ST_SetCRS(ST_GeomFromWKB(?), 'OGC:CRS84')
                )
                """,
                [
                    (
                        r["name"],
                        r["clear_radius_m"],
                        r["reason"],
                        r["source_ids"],
                        drop_wgs84.iloc[i].wkb,
                    )
                    for i, r in enumerate(dropped_rows)
                ],
            )

        # Write preview GeoJSON (launch points + clear circles) for visual inspection
        preview_features = []
        for i, r in enumerate(spot_rows):
            pt = launch_wgs84.iloc[i]
            circ = circle_wgs84.iloc[i]
            props = {
                "spot_id": r["spot_id"],
                "name": r["name"],
                "clear_radius_m": r["clear_radius_m"],
                "open_area_m2": r["open_area_m2"],
                "dominant_class": r["dominant_class"],
                "surface": r["surface"],
            }
            preview_features.append(
                {
                    "type": "Feature",
                    "geometry": mapping(pt),
                    "properties": {**props, "feature_kind": "launch_point"},
                }
            )
            preview_features.append(
                {
                    "type": "Feature",
                    "geometry": mapping(circ),
                    "properties": {**props, "feature_kind": "clear_circle"},
                }
            )
        PREVIEW_GEOJSON_PATH.write_text(
            json.dumps({"type": "FeatureCollection", "features": preview_features})
        )

        summary = {
            "dissolved_areas": len(dissolved_polys),
            "launch_spots": len(spot_rows),
            "dropped_areas": len(dropped_rows),
            "max_clear_radius_m": max(r["clear_radius_m"] for r in spot_rows),
        }
        log.info("Candidates complete: %s", summary)
        log.info("Visual preview written to %s", PREVIEW_GEOJSON_PATH)
        return summary
    finally:
        con.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    build_candidates()


if __name__ == "__main__":
    main()
