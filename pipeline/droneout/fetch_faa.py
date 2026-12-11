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

from droneout.config import (
    CITY_BBOX_WGS84,
    FAA_ARCGIS_BASE,
    HTTP_USER_AGENT,
    RAW_DIR,
)
from droneout.db import connect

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
        pad_deg=0.08,  # > 3.5 NM so nearby stadiums whose ring overlaps FoCo are caught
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


def _get_working_bbox() -> tuple[float, float, float, float]:
    meta_path = RAW_DIR / "overture_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        bbox = meta.get("working_area_bbox_wgs84")
        if bbox and len(bbox) == 4:
            return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    return CITY_BBOX_WGS84


def _query_arcgis_geojson(
    client: httpx.Client,
    spec: FaaLayerSpec,
    bbox: tuple[float, float, float, float],
) -> dict[str, Any]:
    x0, y0, x1, y1 = bbox
    pad = spec.pad_deg
    url = f"{FAA_ARCGIS_BASE}/{spec.service}/FeatureServer/0/query"
    all_features: list[dict[str, Any]] = []
    offset = 0
    page_size = 1000

    while True:
        params = {
            "geometry": f"{x0 - pad},{y0 - pad},{x1 + pad},{y1 + pad}",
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
        resp = client.get(url, params=params)
        resp.raise_for_status()
        payload = resp.json()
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
    con = connect(load_httpfs=False)
    try:
        for table_name, (path, count) in layer_paths.items():
            if count > 0:
                con.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} AS
                    SELECT * REPLACE (ST_SetCRS(geom, 'OGC:CRS84') AS geom)
                    FROM ST_Read('{path.as_posix()}')
                    """
                )
            else:
                con.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} (
                        name VARCHAR,
                        geom GEOMETRY
                    )
                    """
                )
    finally:
        con.close()


def fetch_faa(*, force: bool = False) -> dict[str, int]:
    """Download FAA airspace GeoJSON layers and load them into DuckDB."""
    FAA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = FAA_RAW_DIR / "meta.json"
    layer_files = {
        spec.table_name: FAA_RAW_DIR / f"{spec.table_name}.geojson" for spec in FAA_LAYERS
    }

    if not force and meta_path.exists() and all(p.exists() for p in layer_files.values()):
        meta = json.loads(meta_path.read_text())
        counts: dict[str, int] = meta["counts"]
        _load_into_duckdb({k: (layer_files[k], counts[k]) for k in counts})
        log.info("Using cached FAA GeoJSON layers (%s): %s", meta["fetched_at_utc"], counts)
        return counts

    bbox = _get_working_bbox()
    counts = {}
    layer_paths: dict[str, tuple[Path, int]] = {}

    with httpx.Client(headers={"User-Agent": HTTP_USER_AGENT}, timeout=60.0) as client:
        for spec in FAA_LAYERS:
            log.info("Fetching FAA layer %s...", spec.service)
            fc = _query_arcgis_geojson(client, spec, bbox)
            out_path = layer_files[spec.table_name]
            out_path.write_text(json.dumps(fc))
            n = len(fc["features"])
            counts[spec.table_name] = n
            layer_paths[spec.table_name] = (out_path, n)
            log.info("  %s -> %d features", spec.table_name, n)

    _load_into_duckdb(layer_paths)

    meta = {
        "fetched_at_utc": datetime.now(UTC).isoformat(),
        "bbox_wgs84": list(bbox),
        "counts": counts,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    log.info("FAA fetch complete: %s", counts)
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Fetch FAA airspace layers")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_faa(force=args.force)


if __name__ == "__main__":
    main()
