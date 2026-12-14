"""Fetch FAA UAS Facility Map, stadiums, restrictions, and fixed sites (Milestone M1).

Saves raw GeoJSON layers under `pipeline/data/raw/faa/` with a fetch timestamp,
and loads them into DuckDB tables (`faa_*`) for downstream spatial joins.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from droneout.config import FAA_ARCGIS_BASE, HTTP_USER_AGENT, LOG_FORMAT, RAW_DIR
from droneout.db import connect, get_working_bbox

log = logging.getLogger(__name__)

FAA_RAW_DIR = RAW_DIR / "faa"


@dataclass(frozen=True)
class FaaLayerSpec:
    table_name: str
    service: str
    out_fields: str
    pad_deg: float = 0.0


FAA_LAYERS: tuple[FaaLayerSpec, ...] = (
    FaaLayerSpec(
        table_name="faa_uas_grid",
        service="FAA_UAS_FacilityMap_Data",
        out_fields="CEILING,APT1_NAME,APT1_ICAO,UNIT",
        pad_deg=0.02,
    ),
    FaaLayerSpec(
        table_name="faa_stadiums",
        service="Stadiums",
        out_fields="NAME,CITY,STATE,STATUS_CODE",
        pad_deg=0.08,  # > 3.5 NM so nearby stadiums whose ring overlaps the city are caught
    ),
    FaaLayerSpec(
        table_name="faa_fixed_sites",
        service="Recreational_Flyer_Fixed_Sites",
        out_fields="SITE_NAME,CITY,STATE,CEILING,BOUNDARY,UNIT,POC,LATITUDE,LONGITUDE",
        pad_deg=0.22,  # ~20 km search radius
    ),
    FaaLayerSpec(
        table_name="faa_nsr",
        service="Part_Time_National_Security_UAS_Flight_Restrictions",
        out_fields="*",
        pad_deg=0.02,
    ),
    FaaLayerSpec(
        table_name="faa_prohibited",
        service="Prohibited_Areas",
        out_fields="*",
        pad_deg=0.02,
    ),
    FaaLayerSpec(
        table_name="faa_defense_tfr",
        service="National_Defense_Airspace_TFR_Areas",
        out_fields="*",
        pad_deg=0.02,
    ),
)


def _query_arcgis_geojson(
    client: httpx.Client,
    spec: FaaLayerSpec,
    bbox: tuple[float, float, float, float],
) -> dict[str, Any]:
    min_lon, min_lat, max_lon, max_lat = bbox
    pad_deg = spec.pad_deg
    url = f"{FAA_ARCGIS_BASE}/{spec.service}/FeatureServer/0/query"
    all_features: list[dict[str, Any]] = []
    offset = 0
    page_size = 1000

    while True:
        params = {
            "geometry": (
                f"{min_lon - pad_deg},{min_lat - pad_deg},{max_lon + pad_deg},{max_lat + pad_deg}"
            ),
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "where": "1=1",
            "outFields": spec.out_fields,
            "returnGeometry": "true",
            "outSR": "4326",
            "resultRecordCount": str(page_size),
            "resultOffset": str(offset),
            "f": "geojson",
        }
        response = client.get(url, params=params)
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise RuntimeError(f"FAA ArcGIS error for {spec.service}: {payload['error']}")
        if payload.get("type") != "FeatureCollection":
            raise RuntimeError(f"Unexpected FAA payload for {spec.service}: {list(payload.keys())}")

        features = payload.get("features", [])
        all_features.extend(features)
        if not payload.get("exceededTransferLimit") or len(features) < page_size:
            break
        offset += len(features)

    return {"type": "FeatureCollection", "features": all_features}


def _load_into_duckdb(layer_paths: dict[str, tuple[Path, int]]) -> None:
    with connect(load_httpfs=False) as connection:
        for table_name, (path, feature_count) in layer_paths.items():
            if feature_count > 0:
                connection.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} AS
                    SELECT * REPLACE (ST_SetCRS(geom, 'OGC:CRS84') AS geom)
                    FROM ST_Read('{path.as_posix()}')
                    """
                )
            else:
                connection.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} (
                        name VARCHAR,
                        geom GEOMETRY
                    )
                    """
                )


def fetch_faa(*, force: bool = False) -> dict[str, int]:
    """Download FAA airspace GeoJSON layers and load them into DuckDB."""
    FAA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = FAA_RAW_DIR / "meta.json"
    layer_files = {
        spec.table_name: FAA_RAW_DIR / f"{spec.table_name}.geojson" for spec in FAA_LAYERS
    }

    if not force and meta_path.exists() and all(path.exists() for path in layer_files.values()):
        metadata = json.loads(meta_path.read_text())
        counts: dict[str, int] = metadata["counts"]
        _load_into_duckdb(
            {table_name: (layer_files[table_name], counts[table_name]) for table_name in counts}
        )
        log.info("Using cached FAA GeoJSON layers (%s): %s", metadata["fetched_at_utc"], counts)
        return counts

    bbox = get_working_bbox()
    counts = {}
    layer_paths: dict[str, tuple[Path, int]] = {}

    with httpx.Client(headers={"User-Agent": HTTP_USER_AGENT}, timeout=60.0) as client:
        for spec in FAA_LAYERS:
            log.info("Fetching FAA layer %s...", spec.service)
            feature_collection = _query_arcgis_geojson(client, spec, bbox)
            output_path = layer_files[spec.table_name]
            output_path.write_text(json.dumps(feature_collection))
            feature_count = len(feature_collection["features"])
            counts[spec.table_name] = feature_count
            layer_paths[spec.table_name] = (output_path, feature_count)
            log.info("  %s -> %d features", spec.table_name, feature_count)

    _load_into_duckdb(layer_paths)

    metadata = {
        "fetched_at_utc": datetime.now(UTC).isoformat(),
        "bbox_wgs84": list(bbox),
        "counts": counts,
    }
    meta_path.write_text(json.dumps(metadata, indent=2) + "\n")
    log.info("FAA fetch complete: %s", counts)
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="Fetch FAA airspace layers")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_faa(force=args.force)


if __name__ == "__main__":
    main()
