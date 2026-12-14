"""Spatial index bundle loaded once from DuckDB for per-spot feature extraction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

import duckdb
import geopandas as gpd
import numpy as np
from shapely import STRtree, wkb
from shapely.geometry.base import BaseGeometry

from droneout.candidates_geom import POWER_LINE_CLASSES
from droneout.config import (
    AMENITY_CLASSES,
    CRIT_POWER_BUFFER_M,
    CRITICAL_POWER_CLASSES,
    EXCLUDED_NEARBY_NAME_PATTERNS,
    EXPORT_CRS,
    HARD_NO_DEFAULT_BUFFER_M,
    HARD_NO_NAME_KEYWORDS,
    HARD_NO_PLACE_BUFFERS_M,
    METRIC_CRS,
    NEARBY_PLACE_CATEGORIES,
    SOFT_SENSITIVE_PLACE_CATEGORIES,
)
from droneout.db import clean_str, read_gdf_metric, table_exists
from droneout.score import estimate_building_height


class HardSiteItem(NamedTuple):
    """Hard-no geometry with display name, normalized category, and exclusion buffer."""

    geometry: BaseGeometry
    name: str
    category: str
    buffer_m: float


class SoftSiteItem(NamedTuple):
    """Soft-sensitive area or POI (school, hospital, residential) for proximity penalty."""

    geometry: BaseGeometry
    label: str


class NearbyPlaceItem(NamedTuple):
    """Post-flight amenity POI (cafe, restaurant, brewery, hobby shop)."""

    geometry: BaseGeometry
    name: str
    category_label: str


class ProtectedAreaMeta(NamedTuple):
    name: str | None
    land_class: str | None


class FaaGridMeta(NamedTuple):
    ceiling_ft: int
    airport_name: str | None


class RawCandidateItem(NamedTuple):
    geometry: BaseGeometry
    surface: str | None
    land_class: str | None
    area_m2: float


@dataclass(frozen=True)
class SpatialContext:
    """Pre-indexed metric-CRS context layers queried by features.py for each launch spot."""

    building_tree: STRtree | None
    building_heights: list[tuple[float, bool]]
    tree_tree: STRtree | None
    tree_geometries: list[BaseGeometry]
    power_line_tree: STRtree | None
    power_line_geometries: list[BaseGeometry]
    tower_tree: STRtree | None
    tower_geometries: list[BaseGeometry]
    critical_power_tree: STRtree | None
    critical_power_sites: list[HardSiteItem]
    helipad_tree: STRtree | None
    helipad_geometries: list[BaseGeometry]
    amenity_trees: dict[str, tuple[STRtree | None, list[BaseGeometry]]]
    soft_area_tree: STRtree | None
    soft_areas: list[SoftSiteItem]
    hard_landuse_tree: STRtree | None
    hard_landuse: list[HardSiteItem]
    hard_poi_tree: STRtree | None
    hard_pois: list[HardSiteItem]
    soft_poi_tree: STRtree | None
    soft_pois: list[SoftSiteItem]
    nearby_tree: STRtree | None
    nearby_items: list[NearbyPlaceItem]
    protected_tree: STRtree | None
    protected_metadata: list[ProtectedAreaMeta]
    faa_tree: STRtree | None
    faa_metadata: list[FaaGridMeta]
    federal_tree: STRtree | None
    federal_names: list[str]
    stadium_geometries: list[BaseGeometry]
    stadium_names: list[str]
    raw_candidate_tree: STRtree | None
    raw_candidate_items: list[RawCandidateItem]


SOFT_SUBTYPE_LABELS: dict[str, str] = {
    "residential": "residential",
    "education": "school",
    "medical": "hospital",
}
HARD_LANDUSE_SUBTYPES = frozenset({"cemetery", "religious", "military"})
HARD_LANDUSE_CLASSES = frozenset({"cemetery", "grave_yard", "religious", "military"})


def _build_tree(geometries: list[BaseGeometry]) -> STRtree | None:
    return STRtree(geometries) if geometries else None


def _load_federal_zones(
    connection: duckdb.DuckDBPyConnection,
) -> tuple[list[BaseGeometry], list[str]]:
    geometries: list[BaseGeometry] = []
    zone_names: list[str] = []
    for table_name in ("faa_nsr", "faa_prohibited", "faa_defense_tfr"):
        if not table_exists(connection, table_name):
            continue
        rows = connection.execute(
            f"SELECT ST_AsWKB(geom) FROM {table_name} WHERE geom IS NOT NULL"
        ).fetchall()
        if not rows:
            continue
        projected = gpd.GeoSeries(
            [wkb.loads(bytes(row[0])) for row in rows], crs=EXPORT_CRS
        ).to_crs(METRIC_CRS)
        label = table_name.replace("faa_", "").upper()
        for geometry in projected:
            geometries.append(geometry)
            zone_names.append(label)
    return geometries, zone_names


def _classify_hard_poi(name: str, category: str, taxonomy: str) -> tuple[str, float] | None:
    if category in HARD_NO_PLACE_BUFFERS_M:
        return (category, HARD_NO_PLACE_BUFFERS_M[category])
    lower_name = name.lower()
    matched_keyword = next(
        (
            keyword
            for keyword in HARD_NO_NAME_KEYWORDS
            if keyword in lower_name or keyword in taxonomy
        ),
        None,
    )
    return (matched_keyword, HARD_NO_DEFAULT_BUFFER_M) if matched_keyword is not None else None


def _extract_avoid_items(
    avoid_areas_gdf: gpd.GeoDataFrame,
) -> tuple[list[SoftSiteItem], list[HardSiteItem]]:
    soft_areas: list[SoftSiteItem] = []
    hard_landuse: list[HardSiteItem] = []
    for row in avoid_areas_gdf.itertuples(index=False):
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            continue
        soft_label = SOFT_SUBTYPE_LABELS.get(str(row.subtype))
        if soft_label:
            soft_areas.append(SoftSiteItem(geometry, soft_label))
        if row.subtype in HARD_LANDUSE_SUBTYPES or row.cls in HARD_LANDUSE_CLASSES:
            category = row.cls if row.cls in ("cemetery", "grave_yard") else row.subtype
            hard_landuse.append(
                HardSiteItem(
                    geometry,
                    clean_str(row.name) or category.title(),
                    str(category),
                    HARD_NO_DEFAULT_BUFFER_M,
                )
            )
    return soft_areas, hard_landuse


def _extract_place_items(
    places_gdf: gpd.GeoDataFrame,
) -> tuple[list[HardSiteItem], list[SoftSiteItem]]:
    hard_pois: list[HardSiteItem] = []
    soft_pois: list[SoftSiteItem] = []
    for row in places_gdf.itertuples(index=False):
        geometry = row.geometry
        if (
            clean_str(row.operating_status) == "permanently_closed"
            or geometry is None
            or geometry.is_empty
        ):
            continue
        name = clean_str(row.name) or "Sensitive site"
        category = clean_str(row.basic_category) or ""
        taxonomy = (clean_str(row.taxonomy_primary) or "").lower()
        hard_match = _classify_hard_poi(name, category, taxonomy)
        if hard_match is not None:
            hard_pois.append(HardSiteItem(geometry, name, hard_match[0], hard_match[1]))
        if category in SOFT_SENSITIVE_PLACE_CATEGORIES:
            soft_pois.append(
                SoftSiteItem(geometry, "hospital" if category == "hospital" else "school")
            )
    return hard_pois, soft_pois


def _extract_power_items(
    power_gdf: gpd.GeoDataFrame,
) -> tuple[list[BaseGeometry], list[BaseGeometry], list[HardSiteItem]]:
    power_line_geometries: list[BaseGeometry] = []
    tower_geometries: list[BaseGeometry] = []
    critical_power_sites: list[HardSiteItem] = []
    for row in power_gdf.itertuples(index=False):
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            continue
        (power_line_geometries if row.cls in POWER_LINE_CLASSES else tower_geometries).append(
            geometry
        )
        if row.cls in CRITICAL_POWER_CLASSES:
            critical_power_sites.append(
                HardSiteItem(
                    geometry,
                    clean_str(row.name) or "Power facility",
                    str(row.cls),
                    CRIT_POWER_BUFFER_M,
                )
            )
    return power_line_geometries, tower_geometries, critical_power_sites


def _extract_building_heights(buildings_gdf: gpd.GeoDataFrame) -> list[tuple[float, bool]]:
    heights: list[tuple[float, bool]] = []
    for row in buildings_gdf.itertuples(index=False):
        height_m = None if (row.height is None or np.isnan(row.height)) else float(row.height)
        num_floors = (
            None if (row.num_floors is None or np.isnan(row.num_floors)) else float(row.num_floors)
        )
        heights.append(estimate_building_height(height_m, num_floors, float(row.geometry.area)))
    return heights


def load_spatial_context(
    connection: duckdb.DuckDBPyConnection,
    protected_gdf: gpd.GeoDataFrame,
    raw_candidates_gdf: gpd.GeoDataFrame,
) -> SpatialContext:
    """Load and spatially index all context tables in the active city's metric CRS."""
    buildings_gdf = read_gdf_metric(
        connection, "SELECT height, num_floors, ST_AsWKB(geometry) AS geometry FROM buildings"
    )
    trees_gdf = read_gdf_metric(
        connection, "SELECT subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM trees"
    )
    power_gdf = read_gdf_metric(
        connection, "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM power"
    )
    helipads_gdf = read_gdf_metric(
        connection, "SELECT name, ST_AsWKB(geometry) AS geometry FROM helipads"
    )
    amenities_gdf = read_gdf_metric(
        connection, "SELECT class AS cls, ST_AsWKB(geometry) AS geometry FROM amenities"
    )
    avoid_areas_gdf = read_gdf_metric(
        connection,
        "SELECT name, subtype, class AS cls, ST_AsWKB(geometry) AS geometry FROM avoid_areas",
    )
    places_gdf = read_gdf_metric(
        connection,
        "SELECT name, basic_category, taxonomy_primary, operating_status, "
        "ST_AsWKB(geometry) AS geometry FROM places_sensitive",
    )
    exclude_sql = " AND ".join(
        f"name NOT ILIKE '%{pattern}%'" for pattern in EXCLUDED_NEARBY_NAME_PATTERNS
    )
    nearby_gdf = (
        read_gdf_metric(
            connection,
            "SELECT name, basic_category, ST_AsWKB(geometry) AS geometry FROM places_nearby "
            f"WHERE {exclude_sql}",
        )
        if table_exists(connection, "places_nearby")
        else gpd.GeoDataFrame(geometry=[], crs=METRIC_CRS)
    )
    faa_grid_gdf = read_gdf_metric(
        connection, "SELECT CEILING, APT1_NAME, ST_AsWKB(geom) AS geometry FROM faa_uas_grid"
    )
    faa_stadiums_gdf = read_gdf_metric(
        connection, "SELECT NAME, ST_AsWKB(geom) AS geometry FROM faa_stadiums"
    )

    federal_geometries, federal_names = _load_federal_zones(connection)
    power_line_geometries, tower_geometries, critical_power_sites = _extract_power_items(power_gdf)
    soft_areas, hard_landuse = _extract_avoid_items(avoid_areas_gdf)
    hard_pois, soft_pois = _extract_place_items(places_gdf)

    amenity_trees = {
        amenity_class: (
            _build_tree(
                amenity_geometries := amenities_gdf[
                    amenities_gdf["cls"] == amenity_class
                ].geometry.tolist()
            ),
            amenity_geometries,
        )
        for amenity_class in AMENITY_CLASSES
    }
    nearby_items = [
        NearbyPlaceItem(row.geometry, name, label)
        for row in nearby_gdf.itertuples(index=False)
        if row.geometry is not None
        and not row.geometry.is_empty
        and (name := clean_str(row.name))
        and (label := NEARBY_PLACE_CATEGORIES.get(clean_str(row.basic_category) or ""))
    ]
    raw_candidate_items = [
        RawCandidateItem(
            row.geometry, clean_str(row.surface), clean_str(row.cls), float(row.geometry.area)
        )
        for row in raw_candidates_gdf.itertuples(index=False)
        if row.geometry is not None and not row.geometry.is_empty
    ]

    building_geometries = buildings_gdf.geometry.tolist()
    tree_geometries = trees_gdf.geometry.tolist()
    helipad_geometries = helipads_gdf.geometry.tolist()
    protected_geometries = protected_gdf.geometry.tolist()
    faa_geometries = faa_grid_gdf.geometry.tolist()

    return SpatialContext(
        building_tree=_build_tree(building_geometries),
        building_heights=_extract_building_heights(buildings_gdf),
        tree_tree=_build_tree(tree_geometries),
        tree_geometries=tree_geometries,
        power_line_tree=_build_tree(power_line_geometries),
        power_line_geometries=power_line_geometries,
        tower_tree=_build_tree(tower_geometries),
        tower_geometries=tower_geometries,
        critical_power_tree=_build_tree([item.geometry for item in critical_power_sites]),
        critical_power_sites=critical_power_sites,
        helipad_tree=_build_tree(helipad_geometries),
        helipad_geometries=helipad_geometries,
        amenity_trees=amenity_trees,
        soft_area_tree=_build_tree([item.geometry for item in soft_areas]),
        soft_areas=soft_areas,
        hard_landuse_tree=_build_tree([item.geometry for item in hard_landuse]),
        hard_landuse=hard_landuse,
        hard_poi_tree=_build_tree([item.geometry for item in hard_pois]),
        hard_pois=hard_pois,
        soft_poi_tree=_build_tree([item.geometry for item in soft_pois]),
        soft_pois=soft_pois,
        nearby_tree=_build_tree([item.geometry for item in nearby_items]),
        nearby_items=nearby_items,
        protected_tree=_build_tree(protected_geometries),
        protected_metadata=[
            ProtectedAreaMeta(clean_str(row.name), clean_str(row.cls))
            for row in protected_gdf.itertuples(index=False)
        ],
        faa_tree=_build_tree(faa_geometries),
        faa_metadata=[
            FaaGridMeta(int(row.CEILING), clean_str(row.APT1_NAME))
            for row in faa_grid_gdf.itertuples(index=False)
        ],
        federal_tree=_build_tree(federal_geometries),
        federal_names=federal_names,
        stadium_geometries=faa_stadiums_gdf.geometry.tolist(),
        stadium_names=[
            clean_str(row.NAME) or "Stadium" for row in faa_stadiums_gdf.itertuples(index=False)
        ],
        raw_candidate_tree=_build_tree([item.geometry for item in raw_candidate_items]),
        raw_candidate_items=raw_candidate_items,
    )
