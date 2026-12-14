"""Validate and export spots.geojson, overlays.geojson, and meta.json (Milestone M3).

All exported spots are validated against `droneout.schema.SpotFeatureCollection`
before writing to `web/public/data/<city>/`.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import geopandas as gpd
from shapely import wkb
from shapely.geometry import mapping

from droneout.config import (
    ACTIVE_CITY,
    CITIES,
    CITY_NAME,
    EXPORT_CRS,
    LOG_FORMAT,
    METRIC_CRS,
    NM_TO_METERS,
    OVERTURE_RELEASE,
    RAW_DIR,
    REPO_ROOT,
    SCORE_WEIGHTS,
    STADIUM_TFR_RADIUS_NM,
    TIER_GREAT_MIN,
    TIER_OK_MIN,
    WEB_DATA_DIR,
)
from droneout.db import clean_str, connect, table_exists
from droneout.overrides import apply_override, load_overrides
from droneout.reasons import build_reasons
from droneout.schema import (
    NwsGrid,
    PointGeometry,
    SpotFeature,
    SpotFeatureCollection,
    SpotProps,
)
from droneout.score import SpotFeatures, score_spot

log = logging.getLogger(__name__)


def _git_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


COORD_PRECISION = 5


def _round_coords(obj: Any) -> Any:
    """Recursively round GeoJSON coordinate floats to `COORD_PRECISION` decimal places."""
    if isinstance(obj, float):
        return round(obj, COORD_PRECISION)
    if isinstance(obj, (list, tuple)):
        return [_round_coords(x) for x in obj]
    return obj


def _geom_to_geojson(geom: Any) -> dict[str, Any]:
    raw = mapping(geom)
    return {"type": raw["type"], "coordinates": _round_coords(raw["coordinates"])}


def _read_json_field(path: Path, key: str, default: Any = None) -> Any:
    return json.loads(path.read_text()).get(key, default) if path.exists() else default


def _faa_overlay_features(connection: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    if not table_exists(connection, "faa_uas_grid"):
        return []
    rows = connection.execute(
        "SELECT CEILING, APT1_NAME, ST_AsWKB(geom) FROM faa_uas_grid WHERE geom IS NOT NULL"
    ).fetchall()
    return [
        {
            "type": "Feature",
            "geometry": _geom_to_geojson(wkb.loads(bytes(geom_wkb))),
            "properties": {
                "layer": "faa_grid",
                "ceilingFt": int(ceiling),
                "airport": clean_str(airport_name) or "Controlled Airspace",
            },
        }
        for ceiling, airport_name, geom_wkb in rows
    ]


def _protected_overlay_features(connection: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    if not table_exists(connection, "protected"):
        return []
    rows = connection.execute(
        "SELECT name, class, ST_AsWKB(geometry) FROM protected WHERE name IS NOT NULL"
    ).fetchall()
    if not rows:
        return []
    geoms = [wkb.loads(bytes(row[2])) for row in rows]
    simplified = (
        gpd.GeoSeries(geoms, crs=EXPORT_CRS)
        .to_crs(METRIC_CRS)
        .simplify(5.0, preserve_topology=True)
        .to_crs(EXPORT_CRS)
    )
    return [
        {
            "type": "Feature",
            "geometry": _geom_to_geojson(simplified.iloc[idx]),
            "properties": {
                "layer": "protected",
                "name": str(name),
                "class": clean_str(protected_class) or "protected",
            },
        }
        for idx, (name, protected_class, _) in enumerate(rows)
        if not simplified.iloc[idx].is_empty
    ]


def _stadium_overlay_features(connection: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    if not table_exists(connection, "faa_stadiums"):
        return []
    rows = connection.execute(
        "SELECT NAME, ST_AsWKB(geom) FROM faa_stadiums WHERE geom IS NOT NULL"
    ).fetchall()
    if not rows:
        return []
    geoms = [wkb.loads(bytes(row[1])) for row in rows]
    rings = (
        gpd.GeoSeries(geoms, crs=EXPORT_CRS)
        .to_crs(METRIC_CRS)
        .buffer(STADIUM_TFR_RADIUS_NM * NM_TO_METERS)
        .to_crs(EXPORT_CRS)
    )
    return [
        {
            "type": "Feature",
            "geometry": _geom_to_geojson(rings.iloc[idx]),
            "properties": {
                "layer": "stadium_ring",
                "name": clean_str(name) or "Stadium",
                "radiusNm": STADIUM_TFR_RADIUS_NM,
            },
        }
        for idx, (name, _) in enumerate(rows)
    ]


def _export_overlays(connection: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    features = (
        _faa_overlay_features(connection)
        + _protected_overlay_features(connection)
        + _stadium_overlay_features(connection)
    )
    return {"type": "FeatureCollection", "features": features}


def _build_spot_feature(
    payload_str: str,
    grid: NwsGrid,
    overrides: dict[str, Any],
) -> SpotFeature:
    spot_features = SpotFeatures.model_validate_json(payload_str)
    score_result = score_spot(spot_features)
    props = SpotProps(
        id=spot_features.spot_id,
        name=spot_features.name,
        kind=spot_features.kind,
        tier=score_result.tier,
        score=score_result.score,
        subscores=score_result.subscores,
        reasons=build_reasons(spot_features, score_result),
        warnings=score_result.warnings,
        clearRadiusM=spot_features.clear_radius_m,
        maxBldgH100m=spot_features.max_bldg_h_100m,
        bldgHEstimated=spot_features.bldg_h_estimated,
        nTrees50m=spot_features.n_trees_50m,
        distPowerLineM=spot_features.dist_power_line_m,
        distTowerM=spot_features.dist_tower_m,
        surface=spot_features.surface,
        faaCeilingFt=spot_features.faa_ceiling_ft,
        laancRequired=spot_features.laanc_required,
        stadiumEventNm=spot_features.stadium_event_nm,
        slopeDeg=spot_features.slope_deg,
        slopeP90Deg=spot_features.slope_p90_deg,
        elevM=spot_features.elev_m,
        amenities=spot_features.amenities,
        nearbyPlaces=spot_features.nearby_places,
        nwsGrid=grid,
        sourceIds=spot_features.source_ids,
    )
    if props.id in overrides:
        props = apply_override(props, overrides[props.id])
    return SpotFeature(
        geometry=PointGeometry(coordinates=[spot_features.lon, spot_features.lat]),
        properties=props,
    )


def _write_cities_manifest() -> None:
    manifest = {
        "cities": [
            {
                "slug": city.slug,
                "name": city.name,
                "state": city.state,
                "displayName": city.display_name,
                "center": list(city.center),
                "defaultZoom": city.default_zoom,
            }
            for city in CITIES.values()
        ]
    }
    (WEB_DATA_DIR.parent / "cities.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _build_meta(total_spots: int, tier_counts: Counter[str]) -> dict[str, Any]:
    return {
        "city": CITY_NAME,
        "citySlug": ACTIVE_CITY.slug,
        "displayName": ACTIVE_CITY.display_name,
        "overtureRelease": OVERTURE_RELEASE,
        "faaFetchedAtUtc": _read_json_field(RAW_DIR / "faa" / "meta.json", "fetched_at_utc"),
        "demSource": "USGS 3DEP 1/3 arc-second",
        "demTiles": _read_json_field(RAW_DIR / "dem_meta.json", "tiles", []),
        "generatedAtUtc": datetime.now(UTC).isoformat(),
        "gitSha": _git_sha(),
        "scoreWeights": SCORE_WEIGHTS,
        "tierCutoffs": {"great": TIER_GREAT_MIN, "ok": TIER_OK_MIN},
        "totalSpots": total_spots,
        "countsByTier": dict(tier_counts),
    }


def _assert_unique_ids(rows: list[Any]) -> None:
    seen: set[str] = set()
    for spot_id, *_ in rows:
        if spot_id in seen:
            raise RuntimeError(f"Duplicate spot_id detected during export: {spot_id}")
        seen.add(spot_id)


def _spot_sort_key(spot_feature: SpotFeature) -> tuple[bool, int, bool, str]:
    # Flyable spots by descending score (club fields prioritized on tie), then nofly
    return (
        spot_feature.properties.score is None,
        -(spot_feature.properties.score or 0),
        spot_feature.properties.kind != "club_field",
        spot_feature.properties.name.lower(),
    )


def export_all() -> dict[str, Any]:
    """Score spots, validate against schema, and export GeoJSON + meta.json."""
    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect(load_httpfs=False) as connection:
        rows = connection.execute(
            "SELECT f.spot_id, f.payload, g.office, g.grid_x, g.grid_y "
            "FROM spot_features f JOIN spot_nws_grid g USING (spot_id)"
        ).fetchall()
        if not rows:
            raise RuntimeError("No joined spot_features + spot_nws_grid rows found")
        _assert_unique_ids(rows)

        overrides = load_overrides()
        if overrides:
            log.info("Loaded %d ground-truth spot override(s)", len(overrides))

        spot_features = sorted(
            (
                _build_spot_feature(
                    payload,
                    NwsGrid(office=str(office), x=int(grid_x), y=int(grid_y)),
                    overrides,
                )
                for _, payload, office, grid_x, grid_y in rows
            ),
            key=_spot_sort_key,
        )
        tier_counts = Counter(feature.properties.tier for feature in spot_features)
        collection = SpotFeatureCollection.model_validate(
            {"type": "FeatureCollection", "features": spot_features}
        )

        spots_path = WEB_DATA_DIR / "spots.geojson"
        spots_path.write_text(collection.model_dump_json() + "\n")
        overlays = _export_overlays(connection)
        overlays_path = WEB_DATA_DIR / "overlays.geojson"
        overlays_path.write_text(json.dumps(overlays, separators=(",", ":")) + "\n")
        (WEB_DATA_DIR / "meta.json").write_text(
            json.dumps(_build_meta(len(spot_features), tier_counts), indent=2) + "\n"
        )
        _write_cities_manifest()

        summary = {
            "total_spots": len(spot_features),
            "counts_by_tier": dict(tier_counts),
            "spots_kb": round(spots_path.stat().st_size / 1024.0, 1),
            "overlays_kb": round(overlays_path.stat().st_size / 1024.0, 1),
            "overlay_features": len(overlays["features"]),
        }
        log.info("Export complete: %s", summary)
        return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    export_all()


if __name__ == "__main__":
    main()
