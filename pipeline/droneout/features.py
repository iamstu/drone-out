"""Compute per-spot spatial, FAA, DEM, and amenity features (Milestone M3).

Combines launch spots from `spots_geom`, named protected areas (shown as greyed-out
hard-no pins), and FAA Recreational Flyer Fixed Sites (`club_field`) into `spot_features`
in DuckDB.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from shapely import STRtree, wkb
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from droneout.candidates import POWER_LINE_CLASSES, _clean_str, extract_polygons
from droneout.config import (
    EXPORT_CRS,
    HARD_NO_NAME_KEYWORDS,
    HARD_NO_PLACE_BUFFERS_M,
    METRIC_CRS,
    NEARBY_PLACE_CATEGORIES,
    NEARBY_PLACE_MAX_COUNT,
    NEARBY_PLACE_RADIUS_M,
    SOFT_SENSITIVE_PLACE_CATEGORIES,
)
from droneout.db import connect, table_exists
from droneout.fetch_dem import DEM_UTM_PATH, NODATA_VAL, SLOPE_UTM_PATH
from droneout.schema import Amenities, NearbyPlace
from droneout.score import HardNoSite, SpotFeatures, estimate_building_height

log = logging.getLogger(__name__)

NM_TO_METERS = 1852.0
FEET_TO_METERS = 0.3048
POWER_SEARCH_RADIUS_M = 500.0  # Beyond 500 m, overhead lines don't affect local launch scoring
AMENITY_SEARCH_RADIUS_M = 800.0  # ~10-minute walk for restrooms/water/parking
HELIPAD_SEARCH_RADIUS_M = 1500.0  # Query margin for the <1000 m helipad proximity warning
STADIUM_WARN_MAX_NM = 3.5  # 3.0 NM FAA event TFR + 0.5 NM VLOS buffer
FOCO_FALLBACK_ELEV_M = 1525.0  # Mean FoCo elevation used for outlying club fields outside DEM


def _read_gdf(con: Any, query: str, geom_col: str = "geometry") -> gpd.GeoDataFrame:
    cur = con.execute(query)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if not rows:
        return gpd.GeoDataFrame(columns=cols, geometry=geom_col, crs=METRIC_CRS)
    gidx = cols.index(geom_col)
    geoms = [wkb.loads(bytes(r[gidx])) for r in rows]
    recs = [{c: r[i] for i, c in enumerate(cols) if i != gidx} for r in rows]
    return gpd.GeoDataFrame(recs, geometry=geoms, crs=EXPORT_CRS).to_crs(METRIC_CRS)


def _infer_surface(raw_surface: str | None, dominant_class: str | None) -> str:
    clean = _clean_str(raw_surface)
    if clean:
        return clean
    cls = (_clean_str(dominant_class) or "").lower()
    if cls in ("pitch", "grass"):
        return "grass (assumed)"
    if cls == "meadow":
        return "meadow (assumed)"
    if cls in ("park", "recreation_ground"):
        return "park grass (assumed)"
    return "unknown"


def _sample_dem_and_slope(
    dem_src: rasterio.DatasetReader,
    slope_src: rasterio.DatasetReader,
    pt: Point,
    radius_m: float,
) -> tuple[float, float, float]:
    """Return `(slope_deg, slope_p90_deg, elev_m)` at a metric point & clear circle."""
    b = dem_src.bounds
    if not (b.left <= pt.x <= b.right and b.bottom <= pt.y <= b.top):
        return (0.0, 0.0, FOCO_FALLBACK_ELEV_M)

    elev_val = float(next(dem_src.sample([(pt.x, pt.y)]))[0])
    slope_val = float(next(slope_src.sample([(pt.x, pt.y)]))[0])
    if not np.isfinite(elev_val) or elev_val == NODATA_VAL:
        elev_val = FOCO_FALLBACK_ELEV_M
    if not np.isfinite(slope_val) or slope_val == NODATA_VAL:
        slope_val = 0.0

    r = max(radius_m, 15.0)
    x0 = max(b.left, pt.x - r)
    y0 = max(b.bottom, pt.y - r)
    x1 = min(b.right, pt.x + r)
    y1 = min(b.top, pt.y + r)
    if x0 >= x1 or y0 >= y1:
        return (round(slope_val, 1), round(slope_val, 1), round(elev_val, 1))

    win = from_bounds(x0, y0, x1, y1, slope_src.transform).round_offsets().round_lengths()
    arr = slope_src.read(1, window=win)
    valid = arr[np.isfinite(arr) & (arr != NODATA_VAL)]
    p90 = float(np.percentile(valid, 90)) if valid.size > 0 else slope_val
    return (round(slope_val, 1), round(max(slope_val, p90), 1), round(elev_val, 1))


def _nearest_distance(
    tree: STRtree | None,
    geoms: list[BaseGeometry],
    pt: Point,
    max_dist_m: float,
) -> float | None:
    if tree is None or not geoms:
        return None
    idxs = tree.query(pt.buffer(max_dist_m), predicate="intersects")
    if len(idxs) == 0:
        return None
    d = min(float(pt.distance(geoms[int(i)])) for i in idxs)
    return round(d, 1) if d <= max_dist_m else None


def _build_protected_spots(protected_gdf: gpd.GeoDataFrame) -> list[dict[str, Any]]:
    """Build 1 representative no-fly spot per named protected area in the working area."""
    if len(protected_gdf) == 0:
        return []
    best_by_name: dict[str, tuple[float, str, str, str, BaseGeometry]] = {}
    for row in protected_gdf.itertuples(index=False):
        name = _clean_str(row.name)
        if not name:
            continue
        polys = extract_polygons(row.geometry)
        if not polys:
            continue
        largest = max(polys, key=lambda p: p.area)
        prev = best_by_name.get(name)
        if prev is None or largest.area > prev[0]:
            best_by_name[name] = (
                largest.area,
                str(row.id),
                name,
                _clean_str(row.cls) or "protected",
                largest,
            )

    out: list[dict[str, Any]] = []
    for area, oid, name, cls, poly in best_by_name.values():
        pt = poly.representative_point()
        digest = hashlib.sha256(f"protected|{oid}".encode()).hexdigest()[:10]
        out.append(
            {
                "spot_id": f"foco-prot-{digest}",
                "name": name,
                "kind": "park",
                "clear_radius_m": 0.0,
                "open_area_m2": round(area, 1),
                "dominant_class": cls,
                "surface": "natural",
                "source_ids": [oid],
                "launch_pt": pt,
                "circle_geom": pt.buffer(1.0),
            }
        )
    return out


def _build_club_field_spots(fixed_gdf: gpd.GeoDataFrame) -> list[dict[str, Any]]:
    """Build club_field spots from FAA Recreational Flyer Fixed Sites."""
    out: list[dict[str, Any]] = []
    for row in fixed_gdf.itertuples(index=False):
        name = _clean_str(getattr(row, "SITE_NAME", None)) or "FAA Recreational Flying Site"
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        pt = geom if isinstance(geom, Point) else geom.representative_point()
        boundary_ft = getattr(row, "BOUNDARY", None)
        radius_m = 60.0
        if isinstance(boundary_ft, (int, float)) and boundary_ft > 0:
            radius_m = min(120.0, max(30.0, round(float(boundary_ft) * FEET_TO_METERS, 1)))
        digest = hashlib.sha256(f"faa-club|{name}".encode()).hexdigest()[:10]
        out.append(
            {
                "spot_id": f"foco-club-{digest}",
                "name": name,
                "kind": "club_field",
                "clear_radius_m": radius_m,
                "open_area_m2": round(3.14159 * radius_m * radius_m, 1),
                "dominant_class": "club_field",
                "surface": "grass (assumed)",
                "source_ids": [f"faa-fixed-site:{name}"],
                "launch_pt": pt,
                "circle_geom": pt.buffer(radius_m),
            }
        )
    return out


def compute_all_features() -> int:
    """Compute all features for every spot and persist into DuckDB `spot_features`."""
    con = connect(load_httpfs=False)
    try:
        log.info("Loading candidate spots and context layers in %s...", METRIC_CRS)
        spots_gdf = _read_gdf(
            con,
            "SELECT spot_id, name, clear_radius_m, open_area_m2, dominant_class, surface, "
            "source_ids, ST_AsWKB(launch_geom) AS geometry FROM spots_geom",
        )
        cand_raw_gdf = _read_gdf(
            con,
            "SELECT class AS cls, surface, ST_AsWKB(geometry) AS geometry FROM candidates_raw",
        )
        bldg_gdf = _read_gdf(
            con, "SELECT height, num_floors, ST_AsWKB(geometry) AS geometry FROM buildings"
        )
        tree_gdf = _read_gdf(
            con, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM trees"
        )
        power_gdf = _read_gdf(
            con, "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM power"
        )
        helipad_gdf = _read_gdf(con, "SELECT name, ST_AsWKB(geometry) AS geometry FROM helipads")
        amenity_gdf = _read_gdf(
            con, "SELECT class AS cls, ST_AsWKB(geometry) AS geometry FROM amenities"
        )
        avoid_gdf = _read_gdf(
            con,
            "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM avoid_areas",
        )
        protected_gdf = _read_gdf(
            con, "SELECT id, name, class AS cls, ST_AsWKB(geometry) AS geometry FROM protected"
        )
        places_gdf = _read_gdf(
            con,
            "SELECT name, basic_category, taxonomy_primary, operating_status, "
            "ST_AsWKB(geometry) AS geometry FROM places_sensitive",
        )
        nearby_places_gdf = (
            _read_gdf(
                con,
                "SELECT name, basic_category, ST_AsWKB(geometry) AS geometry FROM places_nearby "
                "WHERE name NOT ILIKE '%School%' AND name NOT ILIKE '%LLC%'",
            )
            if table_exists(con, "places_nearby")
            else gpd.GeoDataFrame(geometry=[], crs=METRIC_CRS)
        )
        faa_grid_gdf = _read_gdf(
            con, "SELECT CEILING, APT1_NAME, ST_AsWKB(geom) AS geometry FROM faa_uas_grid"
        )
        faa_stadium_gdf = _read_gdf(
            con, "SELECT NAME, ST_AsWKB(geom) AS geometry FROM faa_stadiums"
        )
        faa_fixed_gdf = (
            _read_gdf(
                con,
                "SELECT SITE_NAME, BOUNDARY, CEILING, ST_AsWKB(geom) AS geometry "
                "FROM faa_fixed_sites",
            )
            if table_exists(con, "faa_fixed_sites")
            else gpd.GeoDataFrame(geometry=[], crs=METRIC_CRS)
        )

        # Federal no-drone restriction polygons (may be empty in FoCo)
        fed_geoms: list[BaseGeometry] = []
        fed_names: list[str] = []
        for tbl in ("faa_nsr", "faa_prohibited", "faa_defense_tfr"):
            if not table_exists(con, tbl):
                continue
            rows = con.execute(
                f"SELECT ST_AsWKB(geom) FROM {tbl} WHERE geom IS NOT NULL"
            ).fetchall()
            if not rows:
                continue
            gs = gpd.GeoSeries([wkb.loads(bytes(r[0])) for r in rows], crs=EXPORT_CRS).to_crs(
                METRIC_CRS
            )
            for g in gs:
                fed_geoms.append(g)
                fed_names.append(tbl.replace("faa_", "").upper())
        fed_tree = STRtree(fed_geoms) if fed_geoms else None

        # Precompute building heights & spatial index
        bldg_geoms = bldg_gdf.geometry.tolist()
        bldg_heights: list[tuple[float, bool]] = []
        for row in bldg_gdf.itertuples(index=False):
            h = None if (row.height is None or np.isnan(row.height)) else float(row.height)
            fl = (
                None
                if (row.num_floors is None or np.isnan(row.num_floors))
                else float(row.num_floors)
            )
            bldg_heights.append(estimate_building_height(h, fl, float(row.geometry.area)))
        bldg_tree = STRtree(bldg_geoms) if bldg_geoms else None

        # Trees spatial index
        tree_geoms = tree_gdf.geometry.tolist()
        tree_tree = STRtree(tree_geoms) if tree_geoms else None

        # Power lines vs towers/poles vs substations/plants
        pl_geoms: list[BaseGeometry] = []
        tw_geoms: list[BaseGeometry] = []
        crit_power: list[tuple[BaseGeometry, str, str]] = []
        for row in power_gdf.itertuples(index=False):
            g = row.geometry
            if g is None or g.is_empty:
                continue
            if row.cls in POWER_LINE_CLASSES:
                pl_geoms.append(g)
            else:
                tw_geoms.append(g)
            if row.cls in ("substation", "plant"):
                crit_power.append((g, _clean_str(row.name) or "Power facility", str(row.cls)))
        pl_tree = STRtree(pl_geoms) if pl_geoms else None
        tw_tree = STRtree(tw_geoms) if tw_geoms else None
        crit_power_geoms = [c[0] for c in crit_power]
        crit_power_tree = STRtree(crit_power_geoms) if crit_power_geoms else None

        # Helipads
        heli_geoms = helipad_gdf.geometry.tolist()
        heli_tree = STRtree(heli_geoms) if heli_geoms else None

        # Amenities split by type
        am_trees: dict[str, tuple[STRtree | None, list[BaseGeometry]]] = {}
        for cls in ("toilets", "drinking_water", "parking"):
            sub = amenity_gdf[amenity_gdf["cls"] == cls].geometry.tolist()
            am_trees[cls] = (STRtree(sub) if sub else None, sub)

        # Soft sensitive polygons & hard-no land_use polygons
        soft_areas: list[tuple[BaseGeometry, str]] = []
        hard_landuse: list[tuple[BaseGeometry, str, str]] = []
        for row in avoid_gdf.itertuples(index=False):
            g = row.geometry
            if g is None or g.is_empty:
                continue
            if row.subtype == "residential":
                soft_areas.append((g, "residential"))
            elif row.subtype == "education":
                soft_areas.append((g, "school"))
            elif row.subtype == "medical":
                soft_areas.append((g, "hospital"))
            if row.subtype in ("cemetery", "religious", "military") or row.cls in (
                "cemetery",
                "grave_yard",
                "religious",
                "military",
            ):
                cat = row.cls if row.cls in ("cemetery", "grave_yard") else row.subtype
                hard_landuse.append((g, _clean_str(row.name) or cat.title(), str(cat)))
        soft_area_tree = STRtree([s[0] for s in soft_areas]) if soft_areas else None
        hard_lu_tree = STRtree([h[0] for h in hard_landuse]) if hard_landuse else None

        # Places: split into hard-no POIs vs soft sensitive POIs
        hard_pois: list[tuple[BaseGeometry, str, str, float]] = []
        soft_pois: list[tuple[BaseGeometry, str]] = []
        for row in places_gdf.itertuples(index=False):
            if _clean_str(row.operating_status) == "permanently_closed":
                continue
            g = row.geometry
            if g is None or g.is_empty:
                continue
            name = _clean_str(row.name) or "Sensitive site"
            cat = _clean_str(row.basic_category) or ""
            tax = (_clean_str(row.taxonomy_primary) or "").lower()
            low_name = name.lower()

            if cat in HARD_NO_PLACE_BUFFERS_M:
                hard_pois.append((g, name, cat, HARD_NO_PLACE_BUFFERS_M[cat]))
            else:
                kw_match = next(
                    (kw for kw in HARD_NO_NAME_KEYWORDS if kw in low_name or kw in tax), None
                )
                if kw_match is not None:
                    hard_pois.append((g, name, kw_match, 50.0))

            if cat in SOFT_SENSITIVE_PLACE_CATEGORIES:
                tag = "hospital" if cat == "hospital" else "school"
                soft_pois.append((g, tag))

        hard_poi_tree = STRtree([p[0] for p in hard_pois]) if hard_pois else None
        soft_poi_tree = STRtree([p[0] for p in soft_pois]) if soft_pois else None

        # Nearby post-flight places (open cafés, restaurants, breweries, hobby shops)
        nearby_items: list[tuple[BaseGeometry, str, str]] = []
        for row in nearby_places_gdf.itertuples(index=False):
            g = row.geometry
            nm = _clean_str(row.name)
            cat = _clean_str(row.basic_category) or ""
            label = NEARBY_PLACE_CATEGORIES.get(cat)
            if g is None or g.is_empty or not nm or not label:
                continue
            nearby_items.append((g, nm, label))
        nearby_tree = STRtree([n[0] for n in nearby_items]) if nearby_items else None

        # Protected polygons
        prot_geoms = protected_gdf.geometry.tolist()
        prot_meta = [
            (_clean_str(r.name), _clean_str(r.cls)) for r in protected_gdf.itertuples(index=False)
        ]
        prot_tree = STRtree(prot_geoms) if prot_geoms else None

        # FAA UAS grid & stadiums
        faa_geoms = faa_grid_gdf.geometry.tolist()
        faa_meta = [
            (int(r.CEILING), _clean_str(r.APT1_NAME)) for r in faa_grid_gdf.itertuples(index=False)
        ]
        faa_tree = STRtree(faa_geoms) if faa_geoms else None

        stadium_geoms = faa_stadium_gdf.geometry.tolist()
        stadium_names = [
            _clean_str(r.NAME) or "Stadium" for r in faa_stadium_gdf.itertuples(index=False)
        ]

        # Candidate raw polygons for exact launch-point surface lookup (avoids bleed from
        # small paved courts/rinks inside large grassy parks)
        cand_raw_items: list[tuple[BaseGeometry, str | None, str | None, float]] = [
            (r.geometry, _clean_str(r.surface), _clean_str(r.cls), float(r.geometry.area))
            for r in cand_raw_gdf.itertuples(index=False)
            if r.geometry is not None and not r.geometry.is_empty
        ]
        cand_raw_tree = STRtree([c[0] for c in cand_raw_items]) if cand_raw_items else None

        # Build unified spot list: park launch spots + named protected spots + club fields
        raw_spots: list[dict[str, Any]] = []
        for row in spots_gdf.itertuples(index=False):
            pt = row.geometry
            # Resolve surface at the exact launch point (prefer smallest containing polygon
            # with explicit surface, else smallest containing polygon's class)
            pt_surface: str | None = None
            pt_cls: str | None = _clean_str(row.dominant_class)
            if cand_raw_tree is not None:
                hits = [
                    cand_raw_items[int(idx)]
                    for idx in cand_raw_tree.query(pt, predicate="intersects")
                ]
                hits.sort(key=lambda item: item[3])  # smallest (most specific) polygon first
                for _, surf, _, _ in hits:
                    if surf:
                        pt_surface = surf
                        break
                if hits and hits[0][2]:
                    pt_cls = hits[0][2]

            raw_spots.append(
                {
                    "spot_id": str(row.spot_id),
                    "name": str(row.name),
                    "kind": "park",
                    "clear_radius_m": float(row.clear_radius_m),
                    "open_area_m2": float(row.open_area_m2),
                    "dominant_class": pt_cls,
                    "surface": _infer_surface(pt_surface, pt_cls),
                    "source_ids": json.loads(str(row.source_ids)),
                    "launch_pt": pt,
                    "circle_geom": pt.buffer(float(row.clear_radius_m)),
                }
            )
        raw_spots.extend(_build_protected_spots(protected_gdf))
        raw_spots.extend(_build_club_field_spots(faa_fixed_gdf))

        # City-wide tree density baseline (trees within 300 m) to detect under-mapped areas
        trees_300m: list[int] = []
        for sp in raw_spots:
            if tree_tree is None:
                trees_300m.append(0)
            else:
                trees_300m.append(
                    len(tree_tree.query(sp["launch_pt"].buffer(300.0), predicate="intersects"))
                )
        median_trees_300m = float(np.median(trees_300m)) if trees_300m else 0.0

        # Precompute WGS84 lon/lat for all spots
        pts_wgs84 = gpd.GeoSeries([sp["launch_pt"] for sp in raw_spots], crs=METRIC_CRS).to_crs(
            EXPORT_CRS
        )

        features_out: list[SpotFeatures] = []
        with rasterio.open(DEM_UTM_PATH) as dem_src, rasterio.open(SLOPE_UTM_PATH) as slope_src:
            for i, sp in enumerate(raw_spots):
                pt: Point = sp["launch_pt"]
                circle: BaseGeometry = sp["circle_geom"]
                wgs_pt: Point = pts_wgs84.iloc[i]

                # Tallest building within 100 m
                max_h = 0.0
                max_h_est = False
                if bldg_tree is not None:
                    for bidx in bldg_tree.query(pt.buffer(100.0), predicate="intersects"):
                        h, est = bldg_heights[int(bidx)]
                        if h > max_h or (h == max_h and not est and max_h_est):
                            max_h, max_h_est = h, est

                # Trees within 50 m
                n_trees = 0
                if tree_tree is not None:
                    buf50 = pt.buffer(50.0)
                    for tidx in tree_tree.query(buf50, predicate="intersects"):
                        tg = tree_geoms[int(tidx)]
                        if tg.geom_type == "Point":
                            n_trees += 1
                        elif tg.geom_type in ("LineString", "MultiLineString"):
                            # Approximate tree count along a tree_row (~8 m crown spacing)
                            n_trees += max(1, round(tg.intersection(buf50).length / 8.0))
                        else:
                            # Approximate tree count inside a wooded polygon (~1 tree per 100 m²)
                            n_trees += max(1, round(tg.intersection(buf50).area / 100.0))
                # In a city with mapped tree zones, 0 trees within 300 m (~28 ha)
                # indicates incomplete OSM tree mapping rather than truly treeless terrain.
                under_mapped = trees_300m[i] == 0

                # Power & helipads
                dist_line = _nearest_distance(pl_tree, pl_geoms, pt, POWER_SEARCH_RADIUS_M)
                dist_tower = _nearest_distance(tw_tree, tw_geoms, pt, POWER_SEARCH_RADIUS_M)
                helipad_dist = _nearest_distance(heli_tree, heli_geoms, pt, HELIPAD_SEARCH_RADIUS_M)

                # Soft sensitive neighbors within 50 m of clear circle
                near_sens: set[str] = set()
                sens_buf = circle.buffer(50.0)
                if soft_area_tree is not None:
                    for sidx in soft_area_tree.query(sens_buf, predicate="intersects"):
                        near_sens.add(soft_areas[int(sidx)][1])
                if soft_poi_tree is not None:
                    for pidx in soft_poi_tree.query(sens_buf, predicate="intersects"):
                        near_sens.add(soft_pois[int(pidx)][1])

                # Hard-no sensitive sites
                hard_sites: list[HardNoSite] = []
                low_spot_name = sp["name"].lower()
                for kw in HARD_NO_NAME_KEYWORDS:
                    if kw in low_spot_name:
                        hard_sites.append(HardNoSite(name=sp["name"], category=kw, distance_m=0.0))
                        break
                if hard_lu_tree is not None:
                    for hidx in hard_lu_tree.query(pt.buffer(50.0), predicate="intersects"):
                        hg, hname, hcat = hard_landuse[int(hidx)]
                        d = float(pt.distance(hg))
                        if d <= 50.0:
                            hard_sites.append(
                                HardNoSite(name=hname, category=hcat, distance_m=round(d, 1))
                            )
                if hard_poi_tree is not None:
                    for pidx in hard_poi_tree.query(pt.buffer(100.0), predicate="intersects"):
                        pg, pname, pcat, pbuf = hard_pois[int(pidx)]
                        d = float(pt.distance(pg))
                        if d <= pbuf:
                            hard_sites.append(
                                HardNoSite(name=pname, category=pcat, distance_m=round(d, 1))
                            )
                if crit_power_tree is not None:
                    for cidx in crit_power_tree.query(pt.buffer(75.0), predicate="intersects"):
                        cg, cname, ccat = crit_power[int(cidx)]
                        d = float(pt.distance(cg))
                        if d <= 75.0:
                            hard_sites.append(
                                HardNoSite(name=cname, category=ccat, distance_m=round(d, 1))
                            )

                # Protected area containment
                prot_name: str | None = None
                prot_cls: str | None = None
                if prot_tree is not None:
                    for pridx in prot_tree.query(pt, predicate="intersects"):
                        pn, pc = prot_meta[int(pridx)]
                        prot_name = pn or prot_name
                        prot_cls = pc or prot_cls
                        if prot_name:
                            break

                # FAA UAS grid ceiling (lowest ceiling if on a grid boundary)
                faa_ceiling: int | None = None
                faa_airport: str | None = None
                if faa_tree is not None:
                    for fidx in faa_tree.query(pt, predicate="intersects"):
                        ceil_ft, apt = faa_meta[int(fidx)]
                        if faa_ceiling is None or ceil_ft < faa_ceiling:
                            faa_ceiling = ceil_ft
                            faa_airport = apt

                # Federal restrictions
                fed_name: str | None = None
                if fed_tree is not None:
                    hits = fed_tree.query(pt, predicate="intersects")
                    if len(hits) > 0:
                        fed_name = fed_names[int(hits[0])]

                # Stadium distance (NM)
                stad_nm: float | None = None
                stad_name: str | None = None
                for sg, sn in zip(stadium_geoms, stadium_names, strict=True):
                    d_nm = float(pt.distance(sg)) / NM_TO_METERS
                    if d_nm <= STADIUM_WARN_MAX_NM and (stad_nm is None or d_nm < stad_nm):
                        stad_nm = round(d_nm, 2)
                        stad_name = sn

                # DEM & slope
                slope_deg, slope_p90, elev_m = _sample_dem_and_slope(
                    dem_src, slope_src, pt, sp["clear_radius_m"]
                )

                # Amenities within 800 m
                t_d = _nearest_distance(*am_trees["toilets"], pt, AMENITY_SEARCH_RADIUS_M)
                w_d = _nearest_distance(*am_trees["drinking_water"], pt, AMENITY_SEARCH_RADIUS_M)
                p_d = _nearest_distance(*am_trees["parking"], pt, AMENITY_SEARCH_RADIUS_M)
                amenities = Amenities(
                    toilet=int(round(t_d)) if t_d is not None else None,
                    water=int(round(w_d)) if w_d is not None else None,
                    parking=int(round(p_d)) if p_d is not None else None,
                )

                # Up to 3 nearest unique-named post-flight places within 600 m
                nearby_found: list[NearbyPlace] = []
                if nearby_tree is not None:
                    cand_nearby: list[tuple[float, str, str]] = []
                    for nidx in nearby_tree.query(
                        pt.buffer(NEARBY_PLACE_RADIUS_M), predicate="intersects"
                    ):
                        ng, nname, nlabel = nearby_items[int(nidx)]
                        d = float(pt.distance(ng))
                        if d <= NEARBY_PLACE_RADIUS_M:
                            cand_nearby.append((d, nname, nlabel))
                    cand_nearby.sort(key=lambda item: item[0])
                    seen_names: set[str] = set()
                    for d, nname, nlabel in cand_nearby:
                        key = nname.lower()
                        if key in seen_names:
                            continue
                        seen_names.add(key)
                        nearby_found.append(
                            NearbyPlace(name=nname, category=nlabel, distanceM=int(round(d)))
                        )
                        if len(nearby_found) >= NEARBY_PLACE_MAX_COUNT:
                            break

                features_out.append(
                    SpotFeatures(
                        spot_id=sp["spot_id"],
                        name=sp["name"],
                        kind=sp["kind"],
                        lon=round(float(wgs_pt.x), 5),
                        lat=round(float(wgs_pt.y), 5),
                        clear_radius_m=sp["clear_radius_m"],
                        open_area_m2=sp["open_area_m2"],
                        max_bldg_h_100m=round(max_h, 1),
                        bldg_h_estimated=max_h_est,
                        n_trees_50m=n_trees,
                        trees_under_mapped=under_mapped,
                        dist_power_line_m=dist_line,
                        dist_tower_m=dist_tower,
                        near_sensitive=sorted(near_sens),
                        hard_no_sites=hard_sites,
                        surface=sp["surface"],
                        faa_ceiling_ft=faa_ceiling,
                        faa_airport_name=faa_airport,
                        federal_restriction_name=fed_name,
                        stadium_event_nm=stad_nm,
                        stadium_name=stad_name,
                        helipad_dist_m=helipad_dist,
                        protected_name=prot_name,
                        protected_class=prot_cls,
                        slope_deg=slope_deg,
                        slope_p90_deg=slope_p90,
                        elev_m=elev_m,
                        amenities=amenities,
                        nearby_places=nearby_found,
                        source_ids=sp["source_ids"],
                    )
                )

        # Persist into DuckDB as JSON payloads
        con.execute("DROP TABLE IF EXISTS spot_features")
        con.execute("CREATE TABLE spot_features (spot_id VARCHAR, payload VARCHAR)")
        rows_to_insert = []
        for feat in features_out:
            d = dataclasses.asdict(feat)
            d["amenities"] = feat.amenities.model_dump()
            d["nearby_places"] = [np_item.model_dump() for np_item in feat.nearby_places]
            rows_to_insert.append((feat.spot_id, json.dumps(d)))
        con.executemany("INSERT INTO spot_features VALUES (?, ?)", rows_to_insert)

        log.info(
            "Computed features for %d spots (median 300 m trees = %.0f)",
            len(features_out),
            median_trees_300m,
        )
        return len(features_out)
    finally:
        con.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    compute_all_features()


if __name__ == "__main__":
    main()
