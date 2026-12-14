"""Compute per-spot spatial, FAA, DEM, amenity, and nearby-place features (Milestone M3).

Context spatial indexes are built in `droneout.features_context`; this module builds the
spot cohorts (parks, protected no-fly pins, FAA club fields) and extracts features per spot.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from shapely import STRtree
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from droneout.candidates_geom import extract_polygons
from droneout.config import (
    CITY_FALLBACK_ELEV_M,
    CITY_ID_PREFIX,
    CRIT_POWER_BUFFER_M,
    EXPORT_CRS,
    FEET_TO_METERS,
    HARD_NO_DEFAULT_BUFFER_M,
    HARD_NO_NAME_KEYWORDS,
    HARD_POI_SEARCH_RADIUS_M,
    LOG_FORMAT,
    METRIC_CRS,
    NEARBY_PLACE_MAX_COUNT,
    NEARBY_PLACE_RADIUS_M,
    NM_TO_METERS,
    STADIUM_WARN_MAX_NM,
)
from droneout.db import clean_str, connect, read_gdf_metric, table_exists
from droneout.features_context import HardSiteItem, SpatialContext, load_spatial_context
from droneout.fetch_dem import DEM_UTM_PATH, NODATA_VAL, SLOPE_UTM_PATH
from droneout.schema import Amenities, NearbyPlace, SpotKind
from droneout.score import HardNoSite, SpotFeatures

log = logging.getLogger(__name__)

POWER_SEARCH_RADIUS_M = 500.0  # Beyond 500 m, overhead lines don't affect local launch scoring
AMENITY_SEARCH_RADIUS_M = 800.0  # ~10-minute walk for restrooms/water/parking
HELIPAD_SEARCH_RADIUS_M = 1500.0  # Query margin for the <1000 m helipad proximity warning
FALLBACK_ELEV_M = CITY_FALLBACK_ELEV_M  # City mean elevation for outlying club fields outside DEM


@dataclass(frozen=True)
class RawSpot:
    """Unified pre-extraction spot record across parks, protected pins, and club fields."""

    spot_id: str
    name: str
    kind: SpotKind
    clear_radius_m: float
    open_area_m2: float
    surface: str
    source_ids: list[str]
    launch_point: Point
    clear_circle: BaseGeometry


def _infer_surface(raw_surface: str | None, dominant_class: str | None) -> str:
    cleaned_surface = clean_str(raw_surface)
    if cleaned_surface:
        return cleaned_surface
    land_class = (clean_str(dominant_class) or "").lower()
    if land_class in ("pitch", "grass"):
        return "grass (assumed)"
    if land_class == "meadow":
        return "meadow (assumed)"
    if land_class in ("park", "recreation_ground"):
        return "park grass (assumed)"
    return "unknown"


def _sample_dem_and_slope(
    dem_dataset: rasterio.DatasetReader,
    slope_dataset: rasterio.DatasetReader,
    point: Point,
    radius_m: float,
) -> tuple[float, float, float]:
    """Return `(slope_deg, slope_p90_deg, elev_m)` at a metric point & clear circle."""
    bounds = dem_dataset.bounds
    if not (bounds.left <= point.x <= bounds.right and bounds.bottom <= point.y <= bounds.top):
        return (0.0, 0.0, FALLBACK_ELEV_M)

    elevation_m = float(next(dem_dataset.sample([(point.x, point.y)]))[0])
    slope_degrees = float(next(slope_dataset.sample([(point.x, point.y)]))[0])
    if not np.isfinite(elevation_m) or elevation_m == NODATA_VAL:
        elevation_m = FALLBACK_ELEV_M
    if not np.isfinite(slope_degrees) or slope_degrees == NODATA_VAL:
        slope_degrees = 0.0

    sample_radius_m = max(radius_m, 15.0)
    min_x = max(bounds.left, point.x - sample_radius_m)
    min_y = max(bounds.bottom, point.y - sample_radius_m)
    max_x = min(bounds.right, point.x + sample_radius_m)
    max_y = min(bounds.top, point.y + sample_radius_m)
    if min_x >= max_x or min_y >= max_y:
        return (round(slope_degrees, 1), round(slope_degrees, 1), round(elevation_m, 1))

    raster_window = (
        from_bounds(min_x, min_y, max_x, max_y, slope_dataset.transform)
        .round_offsets()
        .round_lengths()
    )
    slope_values = slope_dataset.read(1, window=raster_window)
    valid_slopes = slope_values[np.isfinite(slope_values) & (slope_values != NODATA_VAL)]
    p90_slope_degrees = (
        float(np.percentile(valid_slopes, 90)) if valid_slopes.size > 0 else slope_degrees
    )
    return (
        round(slope_degrees, 1),
        round(max(slope_degrees, p90_slope_degrees), 1),
        round(elevation_m, 1),
    )


def _nearest_distance(
    tree: STRtree | None, geometries: list[BaseGeometry], point: Point, max_distance_m: float
) -> float | None:
    if tree is None or not geometries:
        return None
    candidate_indices = tree.query(point.buffer(max_distance_m), predicate="intersects")
    if len(candidate_indices) == 0:
        return None
    nearest_m = min(float(point.distance(geometries[int(index)])) for index in candidate_indices)
    return round(nearest_m, 1) if nearest_m <= max_distance_m else None


def _build_protected_spots(protected_gdf: gpd.GeoDataFrame) -> list[RawSpot]:
    """Build 1 representative no-fly spot per named protected area in the working area."""
    if len(protected_gdf) == 0:
        return []
    largest_by_name: dict[str, tuple[float, str, str, BaseGeometry]] = {}
    for row in protected_gdf.itertuples(index=False):
        name = clean_str(row.name)
        if not name:
            continue
        polygons = extract_polygons(row.geometry)
        if not polygons:
            continue
        largest_polygon = max(polygons, key=lambda polygon: polygon.area)
        previous = largest_by_name.get(name)
        if previous is None or largest_polygon.area > previous[0]:
            largest_by_name[name] = (largest_polygon.area, str(row.id), name, largest_polygon)

    spots: list[RawSpot] = []
    for area_m2, overture_id, name, polygon in largest_by_name.values():
        launch_point = polygon.representative_point()
        digest = hashlib.sha256(f"protected|{overture_id}".encode()).hexdigest()[:10]
        spots.append(
            RawSpot(
                spot_id=f"{CITY_ID_PREFIX}-prot-{digest}",
                name=name,
                kind="park",
                clear_radius_m=0.0,
                open_area_m2=round(area_m2, 1),
                surface="natural",
                source_ids=[overture_id],
                launch_point=launch_point,
                clear_circle=launch_point.buffer(1.0),
            )
        )
    return spots


def _build_club_field_spots(fixed_sites_gdf: gpd.GeoDataFrame) -> list[RawSpot]:
    """Build club_field spots from FAA Recreational Flyer Fixed Sites."""
    spots: list[RawSpot] = []
    for row in fixed_sites_gdf.itertuples(index=False):
        name = clean_str(getattr(row, "SITE_NAME", None)) or "FAA Recreational Flying Site"
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            continue
        launch_point = geometry if isinstance(geometry, Point) else geometry.representative_point()
        boundary_ft = getattr(row, "BOUNDARY", None)
        radius_m = 60.0
        if isinstance(boundary_ft, (int, float)) and boundary_ft > 0:
            radius_m = min(120.0, max(30.0, round(float(boundary_ft) * FEET_TO_METERS, 1)))
        digest = hashlib.sha256(f"faa-club|{name}".encode()).hexdigest()[:10]
        spots.append(
            RawSpot(
                spot_id=f"{CITY_ID_PREFIX}-club-{digest}",
                name=name,
                kind="club_field",
                clear_radius_m=radius_m,
                open_area_m2=round(math.pi * radius_m * radius_m, 1),
                surface="grass (assumed)",
                source_ids=[f"faa-fixed-site:{name}"],
                launch_point=launch_point,
                clear_circle=launch_point.buffer(radius_m),
            )
        )
    return spots


def _max_building_height(point: Point, context: SpatialContext) -> tuple[float, bool]:
    if context.building_tree is None:
        return (0.0, False)
    max_height_m, is_max_estimated = 0.0, False
    for index in context.building_tree.query(point.buffer(100.0), predicate="intersects"):
        height_m, is_estimated = context.building_heights[int(index)]
        if height_m > max_height_m or (
            height_m == max_height_m and not is_estimated and is_max_estimated
        ):
            max_height_m, is_max_estimated = height_m, is_estimated
    return (round(max_height_m, 1), is_max_estimated)


def _count_trees_50m(point: Point, context: SpatialContext) -> int:
    if context.tree_tree is None:
        return 0
    search_area = point.buffer(50.0)
    tree_count = 0
    for index in context.tree_tree.query(search_area, predicate="intersects"):
        tree_geometry = context.tree_geometries[int(index)]
        if tree_geometry.geom_type == "Point":
            tree_count += 1
        elif tree_geometry.geom_type in ("LineString", "MultiLineString"):
            tree_count += max(
                1, round(tree_geometry.intersection(search_area).length / 8.0)
            )  # ~8 m row spacing
        else:
            tree_count += max(
                1, round(tree_geometry.intersection(search_area).area / 100.0)
            )  # ~1 tree / 100 m2
    return tree_count


def _collect_near_sensitive(clear_circle: BaseGeometry, context: SpatialContext) -> list[str]:
    search_area = clear_circle.buffer(50.0)
    area_labels = (
        {
            context.soft_areas[int(index)].label
            for index in context.soft_area_tree.query(search_area, predicate="intersects")
        }
        if context.soft_area_tree is not None
        else set()
    )
    poi_labels = (
        {
            context.soft_pois[int(index)].label
            for index in context.soft_poi_tree.query(search_area, predicate="intersects")
        }
        if context.soft_poi_tree is not None
        else set()
    )
    return sorted(area_labels | poi_labels)


def _query_hard_sites(
    point: Point,
    tree: STRtree | None,
    items: list[HardSiteItem],
    search_radius_m: float,
) -> list[HardNoSite]:
    if tree is None:
        return []
    matched_sites: list[HardNoSite] = []
    for index in tree.query(point.buffer(search_radius_m), predicate="intersects"):
        site = items[int(index)]
        distance_m = float(point.distance(site.geometry))
        if distance_m <= site.buffer_m:
            matched_sites.append(
                HardNoSite(name=site.name, category=site.category, distance_m=round(distance_m, 1))
            )
    return matched_sites


def _collect_hard_no_sites(name: str, point: Point, context: SpatialContext) -> list[HardNoSite]:
    lower_name = name.lower()
    name_hits = [
        HardNoSite(name=name, category=keyword, distance_m=0.0)
        for keyword in HARD_NO_NAME_KEYWORDS
        if keyword in lower_name
    ][:1]
    return (
        name_hits
        + _query_hard_sites(
            point, context.hard_landuse_tree, context.hard_landuse, HARD_NO_DEFAULT_BUFFER_M
        )
        + _query_hard_sites(
            point, context.hard_poi_tree, context.hard_pois, HARD_POI_SEARCH_RADIUS_M
        )
        + _query_hard_sites(
            point, context.critical_power_tree, context.critical_power_sites, CRIT_POWER_BUFFER_M
        )
    )


def _match_protected(point: Point, context: SpatialContext) -> tuple[str | None, str | None]:
    if context.protected_tree is None:
        return (None, None)
    protected_name: str | None = None
    protected_class: str | None = None
    for index in context.protected_tree.query(point, predicate="intersects"):
        metadata = context.protected_metadata[int(index)]
        protected_name = metadata.name or protected_name
        protected_class = metadata.land_class or protected_class
        if protected_name:
            break
    return (protected_name, protected_class)


def _min_faa_ceiling(point: Point, context: SpatialContext) -> tuple[int | None, str | None]:
    if context.faa_tree is None:
        return (None, None)
    min_ceiling_ft: int | None = None
    airport_name: str | None = None
    for index in context.faa_tree.query(point, predicate="intersects"):
        metadata = context.faa_metadata[int(index)]
        if min_ceiling_ft is None or metadata.ceiling_ft < min_ceiling_ft:
            min_ceiling_ft, airport_name = metadata.ceiling_ft, metadata.airport_name
    return (min_ceiling_ft, airport_name)


def _match_federal(point: Point, context: SpatialContext) -> str | None:
    if context.federal_tree is None:
        return None
    matched_indices = context.federal_tree.query(point, predicate="intersects")
    return context.federal_names[int(matched_indices[0])] if len(matched_indices) > 0 else None


def _nearest_stadium(point: Point, context: SpatialContext) -> tuple[float | None, str | None]:
    nearest_nm: float | None = None
    nearest_name: str | None = None
    for stadium_geometry, stadium_name in zip(
        context.stadium_geometries, context.stadium_names, strict=True
    ):
        distance_nm = float(point.distance(stadium_geometry)) / NM_TO_METERS
        if distance_nm <= STADIUM_WARN_MAX_NM and (nearest_nm is None or distance_nm < nearest_nm):
            nearest_nm, nearest_name = round(distance_nm, 2), stadium_name
    return (nearest_nm, nearest_name)


def _find_nearby_places(point: Point, context: SpatialContext) -> list[NearbyPlace]:
    if context.nearby_tree is None:
        return []
    ranked_matches = sorted(
        (
            (float(point.distance(place.geometry)), place)
            for index in context.nearby_tree.query(
                point.buffer(NEARBY_PLACE_RADIUS_M), predicate="intersects"
            )
            for place in [context.nearby_items[int(index)]]
        ),
        key=lambda pair: pair[0],
    )
    nearby_places: list[NearbyPlace] = []
    seen_names: set[str] = set()
    for distance_m, place in ranked_matches:
        if distance_m > NEARBY_PLACE_RADIUS_M or place.name.lower() in seen_names:
            continue
        seen_names.add(place.name.lower())
        nearby_places.append(
            NearbyPlace(name=place.name, category=place.category_label, distanceM=round(distance_m))
        )
        if len(nearby_places) >= NEARBY_PLACE_MAX_COUNT:
            break
    return nearby_places


def _resolve_launch_surface(
    point: Point, default_class: str | None, context: SpatialContext
) -> str:
    if context.raw_candidate_tree is None:
        return _infer_surface(None, default_class)
    overlapping_candidates = sorted(
        (
            context.raw_candidate_items[int(index)]
            for index in context.raw_candidate_tree.query(point, predicate="intersects")
        ),
        key=lambda candidate: candidate.area_m2,
    )
    launch_surface = next((item.surface for item in overlapping_candidates if item.surface), None)
    launch_class = (
        overlapping_candidates[0].land_class
        if overlapping_candidates and overlapping_candidates[0].land_class
        else default_class
    )
    return _infer_surface(launch_surface, launch_class)


def _is_trees_under_mapped(point: Point, context: SpatialContext) -> bool:
    if context.tree_tree is None:
        return True
    return len(context.tree_tree.query(point.buffer(300.0), predicate="intersects")) == 0


def _extract_spot_features(
    spot: RawSpot,
    wgs_point: Point,
    context: SpatialContext,
    dem_dataset: rasterio.DatasetReader,
    slope_dataset: rasterio.DatasetReader,
) -> SpotFeatures:
    point = spot.launch_point
    max_height_m, is_height_estimated = _max_building_height(point, context)
    protected_name, protected_class = _match_protected(point, context)
    faa_ceiling_ft, faa_airport_name = _min_faa_ceiling(point, context)
    stadium_distance_nm, stadium_name = _nearest_stadium(point, context)
    slope_degrees, slope_p90_degrees, elevation_m = _sample_dem_and_slope(
        dem_dataset, slope_dataset, point, spot.clear_radius_m
    )
    toilet_distance_m = _nearest_distance(
        *context.amenity_trees["toilets"], point, AMENITY_SEARCH_RADIUS_M
    )
    water_distance_m = _nearest_distance(
        *context.amenity_trees["drinking_water"], point, AMENITY_SEARCH_RADIUS_M
    )
    parking_distance_m = _nearest_distance(
        *context.amenity_trees["parking"], point, AMENITY_SEARCH_RADIUS_M
    )

    return SpotFeatures(
        spot_id=spot.spot_id,
        name=spot.name,
        kind=spot.kind,
        lon=round(float(wgs_point.x), 5),
        lat=round(float(wgs_point.y), 5),
        clear_radius_m=spot.clear_radius_m,
        open_area_m2=spot.open_area_m2,
        max_bldg_h_100m=max_height_m,
        bldg_h_estimated=is_height_estimated,
        n_trees_50m=_count_trees_50m(point, context),
        trees_under_mapped=_is_trees_under_mapped(point, context),
        dist_power_line_m=_nearest_distance(
            context.power_line_tree, context.power_line_geometries, point, POWER_SEARCH_RADIUS_M
        ),
        dist_tower_m=_nearest_distance(
            context.tower_tree, context.tower_geometries, point, POWER_SEARCH_RADIUS_M
        ),
        near_sensitive=_collect_near_sensitive(spot.clear_circle, context),
        hard_no_sites=_collect_hard_no_sites(spot.name, point, context),
        surface=spot.surface,
        faa_ceiling_ft=faa_ceiling_ft,
        faa_airport_name=faa_airport_name,
        federal_restriction_name=_match_federal(point, context),
        stadium_event_nm=stadium_distance_nm,
        stadium_name=stadium_name,
        helipad_dist_m=_nearest_distance(
            context.helipad_tree, context.helipad_geometries, point, HELIPAD_SEARCH_RADIUS_M
        ),
        protected_name=protected_name,
        protected_class=protected_class,
        slope_deg=slope_degrees,
        slope_p90_deg=slope_p90_degrees,
        elev_m=elevation_m,
        amenities=Amenities(
            toilet=round(toilet_distance_m) if toilet_distance_m is not None else None,
            water=round(water_distance_m) if water_distance_m is not None else None,
            parking=round(parking_distance_m) if parking_distance_m is not None else None,
        ),
        nearby_places=_find_nearby_places(point, context),
        source_ids=spot.source_ids,
    )


def compute_all_features() -> int:
    """Compute all features for every spot and persist into DuckDB `spot_features`."""
    with connect(load_httpfs=False) as connection:
        log.info("Loading candidate spots and context layers in %s...", METRIC_CRS)
        spots_gdf = read_gdf_metric(
            connection,
            "SELECT spot_id, name, clear_radius_m, open_area_m2, dominant_class, surface, "
            "source_ids, ST_AsWKB(launch_geom) AS geometry FROM spots_geom",
        )
        raw_candidates_gdf = read_gdf_metric(
            connection,
            "SELECT class AS cls, surface, ST_AsWKB(geometry) AS geometry FROM candidates_raw",
        )
        protected_gdf = read_gdf_metric(
            connection,
            "SELECT id, name, class AS cls, ST_AsWKB(geometry) AS geometry FROM protected",
        )
        faa_fixed_sites_gdf = (
            read_gdf_metric(
                connection,
                "SELECT SITE_NAME, BOUNDARY, CEILING, ST_AsWKB(geom) AS geometry "
                "FROM faa_fixed_sites",
            )
            if table_exists(connection, "faa_fixed_sites")
            else gpd.GeoDataFrame(geometry=[], crs=METRIC_CRS)
        )

        context = load_spatial_context(connection, protected_gdf, raw_candidates_gdf)

        raw_spots: list[RawSpot] = []
        for row in spots_gdf.itertuples(index=False):
            launch_point = row.geometry
            raw_spots.append(
                RawSpot(
                    spot_id=str(row.spot_id),
                    name=str(row.name),
                    kind="park",
                    clear_radius_m=float(row.clear_radius_m),
                    open_area_m2=float(row.open_area_m2),
                    surface=_resolve_launch_surface(
                        launch_point, clean_str(row.dominant_class), context
                    ),
                    source_ids=json.loads(str(row.source_ids)),
                    launch_point=launch_point,
                    clear_circle=launch_point.buffer(float(row.clear_radius_m)),
                )
            )
        raw_spots.extend(_build_protected_spots(protected_gdf))
        raw_spots.extend(_build_club_field_spots(faa_fixed_sites_gdf))

        launch_points_wgs84 = gpd.GeoSeries(
            [spot.launch_point for spot in raw_spots], crs=METRIC_CRS
        ).to_crs(EXPORT_CRS)

        with (
            rasterio.open(DEM_UTM_PATH) as dem_dataset,
            rasterio.open(SLOPE_UTM_PATH) as slope_dataset,
        ):
            spot_features_list = [
                _extract_spot_features(
                    spot, launch_points_wgs84.iloc[index], context, dem_dataset, slope_dataset
                )
                for index, spot in enumerate(raw_spots)
            ]

        connection.execute("DROP TABLE IF EXISTS spot_features")
        connection.execute("CREATE TABLE spot_features (spot_id VARCHAR, payload VARCHAR)")
        connection.executemany(
            "INSERT INTO spot_features VALUES (?, ?)",
            [
                (spot_features.spot_id, spot_features.model_dump_json())
                for spot_features in spot_features_list
            ],
        )

        log.info("Computed features for %d spots", len(spot_features_list))
        return len(spot_features_list)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    compute_all_features()


if __name__ == "__main__":
    main()
