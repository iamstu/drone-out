"""Validate and export spots.geojson, overlays.geojson, and meta.json (Milestone M3).

All exported spots are validated against `droneout.schema.SpotFeatureCollection`
before writing to `web/public/data/`.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import geopandas as gpd
from shapely import wkb
from shapely.geometry import mapping

from droneout.candidates import _clean_str
from droneout.config import (
    CITY_NAME,
    EXPORT_CRS,
    METRIC_CRS,
    OVERTURE_RELEASE,
    RAW_DIR,
    REPO_ROOT,
    SCORE_WEIGHTS,
    TIER_GREAT_MIN,
    TIER_OK_MIN,
    WEB_DATA_DIR,
)
from droneout.db import connect, table_exists
from droneout.overrides import apply_override, load_overrides
from droneout.reasons import build_reasons
from droneout.schema import (
    Amenities,
    NearbyPlace,
    NwsGrid,
    PointGeometry,
    SpotFeature,
    SpotFeatureCollection,
    SpotProps,
)
from droneout.score import HardNoSite, SpotFeatures, score_spot

log = logging.getLogger(__name__)

NM_TO_METERS = 1852.0


def _git_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except Exception:
        return "unknown"


def _round_coords(obj: Any, digits: int = 5) -> Any:
    """Recursively round GeoJSON coordinate floats to `digits` decimal places."""
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, (list, tuple)):
        return [_round_coords(x, digits) for x in obj]
    return obj


def _geom_to_geojson(geom: Any) -> dict[str, Any]:
    raw = mapping(geom)
    return {
        "type": raw["type"],
        "coordinates": _round_coords(raw["coordinates"], 5),
    }


def _reconstruct_features(payload: dict[str, Any]) -> SpotFeatures:
    return SpotFeatures(
        spot_id=payload["spot_id"],
        name=payload["name"],
        kind=payload["kind"],
        lon=float(payload["lon"]),
        lat=float(payload["lat"]),
        clear_radius_m=float(payload["clear_radius_m"]),
        open_area_m2=float(payload["open_area_m2"]),
        max_bldg_h_100m=float(payload["max_bldg_h_100m"]),
        bldg_h_estimated=bool(payload["bldg_h_estimated"]),
        n_trees_50m=int(payload["n_trees_50m"]),
        trees_under_mapped=bool(payload["trees_under_mapped"]),
        dist_power_line_m=payload["dist_power_line_m"],
        dist_tower_m=payload["dist_tower_m"],
        near_sensitive=list(payload.get("near_sensitive", [])),
        hard_no_sites=[
            HardNoSite(
                name=s["name"],
                category=s["category"],
                distance_m=float(s["distance_m"]),
            )
            for s in payload.get("hard_no_sites", [])
        ],
        surface=str(payload.get("surface", "unknown")),
        faa_ceiling_ft=payload["faa_ceiling_ft"],
        faa_airport_name=payload.get("faa_airport_name"),
        federal_restriction_name=payload.get("federal_restriction_name"),
        stadium_event_nm=payload.get("stadium_event_nm"),
        stadium_name=payload.get("stadium_name"),
        helipad_dist_m=payload.get("helipad_dist_m"),
        protected_name=payload.get("protected_name"),
        protected_class=payload.get("protected_class"),
        slope_deg=float(payload.get("slope_deg", 0.0)),
        slope_p90_deg=float(payload.get("slope_p90_deg", 0.0)),
        elev_m=float(payload.get("elev_m", 0.0)),
        amenities=Amenities(**payload.get("amenities", {})),
        nearby_places=[NearbyPlace(**item) for item in payload.get("nearby_places", [])],
        source_ids=list(payload.get("source_ids", [])),
    )


def _export_overlays(con: Any) -> dict[str, Any]:
    features: list[dict[str, Any]] = []

    # 1. FAA UAS Facility Map grid polygons
    if table_exists(con, "faa_uas_grid"):
        rows = con.execute(
            "SELECT CEILING, APT1_NAME, ST_AsWKB(geom) FROM faa_uas_grid WHERE geom IS NOT NULL"
        ).fetchall()
        for ceiling, apt_name, gwkb in rows:
            geom = wkb.loads(bytes(gwkb))
            features.append(
                {
                    "type": "Feature",
                    "geometry": _geom_to_geojson(geom),
                    "properties": {
                        "layer": "faa_grid",
                        "ceilingFt": int(ceiling),
                        "airport": _clean_str(apt_name) or "Controlled Airspace",
                    },
                }
            )

    # 2. Protected Natural Areas / Open Spaces / State Parks (simplified ~5 m in UTM)
    if table_exists(con, "protected"):
        rows = con.execute(
            "SELECT name, class, ST_AsWKB(geometry) FROM protected WHERE name IS NOT NULL"
        ).fetchall()
        if rows:
            geoms = [wkb.loads(bytes(r[2])) for r in rows]
            simplified = (
                gpd.GeoSeries(geoms, crs=EXPORT_CRS)
                .to_crs(METRIC_CRS)
                .simplify(5.0, preserve_topology=True)
                .to_crs(EXPORT_CRS)
            )
            for i, (name, cls, _) in enumerate(rows):
                if simplified.iloc[i].is_empty:
                    continue
                features.append(
                    {
                        "type": "Feature",
                        "geometry": _geom_to_geojson(simplified.iloc[i]),
                        "properties": {
                            "layer": "protected",
                            "name": str(name),
                            "class": _clean_str(cls) or "protected",
                        },
                    }
                )

    # 3. Canvas Stadium 3 NM event zone ring
    if table_exists(con, "faa_stadiums"):
        rows = con.execute(
            "SELECT NAME, ST_AsWKB(geom) FROM faa_stadiums WHERE geom IS NOT NULL"
        ).fetchall()
        if rows:
            geoms = [wkb.loads(bytes(r[1])) for r in rows]
            rings = (
                gpd.GeoSeries(geoms, crs=EXPORT_CRS)
                .to_crs(METRIC_CRS)
                .buffer(3.0 * NM_TO_METERS)
                .to_crs(EXPORT_CRS)
            )
            for i, (name, _) in enumerate(rows):
                features.append(
                    {
                        "type": "Feature",
                        "geometry": _geom_to_geojson(rings.iloc[i]),
                        "properties": {
                            "layer": "stadium_ring",
                            "name": _clean_str(name) or "Stadium",
                            "radiusNm": 3.0,
                        },
                    }
                )

    return {"type": "FeatureCollection", "features": features}


def export_all() -> dict[str, Any]:
    """Score spots, validate against schema, and export GeoJSON + meta.json."""
    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = connect(load_httpfs=False)
    try:
        rows = con.execute(
            """
            SELECT f.spot_id, f.payload, g.office, g.grid_x, g.grid_y
            FROM spot_features f
            JOIN spot_nws_grid g USING (spot_id)
            """
        ).fetchall()
        if not rows:
            raise RuntimeError("No joined spot_features + spot_nws_grid rows found")

        seen_ids: set[str] = set()
        for sid, *_ in rows:
            if sid in seen_ids:
                raise RuntimeError(f"Duplicate spot_id detected during export: {sid}")
            seen_ids.add(sid)

        overrides = load_overrides()
        if overrides:
            log.info("Loaded %d ground-truth spot override(s)", len(overrides))

        spot_features: list[SpotFeature] = []
        tier_counts: Counter[str] = Counter()

        for _, payload_str, office, gx, gy in rows:
            feat = _reconstruct_features(json.loads(payload_str))
            res = score_spot(feat)
            reasons = build_reasons(feat, res)

            props = SpotProps(
                id=feat.spot_id,
                name=feat.name,
                kind=feat.kind,
                tier=res.tier,
                score=res.score,
                subscores=res.subscores,
                reasons=reasons,
                warnings=res.warnings,
                clearRadiusM=feat.clear_radius_m,
                maxBldgH100m=feat.max_bldg_h_100m,
                bldgHEstimated=feat.bldg_h_estimated,
                nTrees50m=feat.n_trees_50m,
                distPowerLineM=feat.dist_power_line_m,
                distTowerM=feat.dist_tower_m,
                surface=feat.surface,
                faaCeilingFt=feat.faa_ceiling_ft,
                laancRequired=feat.laanc_required,
                stadiumEventNm=feat.stadium_event_nm,
                slopeDeg=feat.slope_deg,
                slopeP90Deg=feat.slope_p90_deg,
                elevM=feat.elev_m,
                amenities=feat.amenities,
                nearbyPlaces=feat.nearby_places,
                nwsGrid=NwsGrid(office=str(office), x=int(gx), y=int(gy)),
                sourceIds=feat.source_ids,
            )
            if props.id in overrides:
                props = apply_override(props, overrides[props.id])

            tier_counts[props.tier] += 1
            spot_features.append(
                SpotFeature(
                    geometry=PointGeometry(coordinates=[feat.lon, feat.lat]),
                    properties=props,
                )
            )

        # Sort: flyable spots by descending score (club fields prioritized on tie), then nofly
        spot_features.sort(
            key=lambda sf: (
                sf.properties.score is None,
                -(sf.properties.score or 0),
                sf.properties.kind != "club_field",
                sf.properties.name.lower(),
            )
        )

        collection = SpotFeatureCollection.model_validate(
            {"type": "FeatureCollection", "features": spot_features}
        )

        spots_path = WEB_DATA_DIR / "spots.geojson"
        spots_json = collection.model_dump_json()
        spots_path.write_text(spots_json + "\n")

        overlays = _export_overlays(con)
        overlays_path = WEB_DATA_DIR / "overlays.geojson"
        overlays_path.write_text(json.dumps(overlays, separators=(",", ":")) + "\n")

        faa_meta_path = RAW_DIR / "faa" / "meta.json"
        faa_fetched = (
            json.loads(faa_meta_path.read_text()).get("fetched_at_utc")
            if faa_meta_path.exists()
            else None
        )
        dem_meta_path = RAW_DIR / "dem_meta.json"
        dem_tiles = (
            json.loads(dem_meta_path.read_text()).get("tiles", []) if dem_meta_path.exists() else []
        )

        meta = {
            "city": CITY_NAME,
            "overtureRelease": OVERTURE_RELEASE,
            "faaFetchedAtUtc": faa_fetched,
            "demSource": "USGS 3DEP 1/3 arc-second",
            "demTiles": dem_tiles,
            "generatedAtUtc": datetime.now(UTC).isoformat(),
            "gitSha": _git_sha(),
            "scoreWeights": SCORE_WEIGHTS,
            "tierCutoffs": {"great": TIER_GREAT_MIN, "ok": TIER_OK_MIN},
            "totalSpots": len(spot_features),
            "countsByTier": dict(tier_counts),
        }
        meta_path = WEB_DATA_DIR / "meta.json"
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")

        summary = {
            "total_spots": len(spot_features),
            "counts_by_tier": dict(tier_counts),
            "spots_kb": round(spots_path.stat().st_size / 1024.0, 1),
            "overlays_kb": round(overlays_path.stat().st_size / 1024.0, 1),
            "overlay_features": len(overlays["features"]),
        }
        log.info("Export complete: %s", summary)
        return summary
    finally:
        con.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    export_all()


if __name__ == "__main__":
    main()
