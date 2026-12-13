"""Resolve and cache NOAA/NWS forecast gridpoints for launch spots (Milestone M3).

Deduplicates spots into ~0.02 deg (~2 km) buckets before calling `api.weather.gov/points`,
and caches lookups in `pipeline/data/raw/nws_grid_cache.json` so reruns stay offline.
"""

from __future__ import annotations

import argparse
import json
import logging
import time

import httpx

from droneout.config import HTTP_USER_AGENT, LOG_FORMAT, NWS_API_BASE, RAW_DIR
from droneout.db import connect

log = logging.getLogger(__name__)

NWS_CACHE_PATH = RAW_DIR / "nws_grid_cache.json"
BUCKET_STEP_DEG = 0.02  # ~2 km; finer than NWS's ~2.5 km grid so nearby spots share 1 lookup


def bucket_key(lat: float, lon: float, step: float = BUCKET_STEP_DEG) -> str:
    """Round (lat, lon) to a ~2 km bucket key for NWS /points deduplication."""
    rounded_lat = round(round(lat / step) * step, 4)
    rounded_lon = round(round(lon / step) * step, 4)
    return f"{rounded_lat:.4f},{rounded_lon:.4f}"


def _fetch_point_grid(client: httpx.Client, lat: float, lon: float) -> dict[str, int | str]:
    url = f"{NWS_API_BASE}/points/{lat:.4f},{lon:.4f}"
    for attempt in range(3):
        resp = client.get(url)
        if resp.status_code == 200:
            props = resp.json()["properties"]
            return {
                "office": str(props["gridId"]),
                "x": int(props["gridX"]),
                "y": int(props["gridY"]),
            }
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(1.0 * (attempt + 1))
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Failed to resolve NWS grid for {lat},{lon}")


def resolve_nws_grids(*, force: bool = False) -> dict[str, int]:
    """Resolve NWS forecast grid cell for every spot in `spot_features`."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[str, dict[str, int | str]] = {}
    if not force and NWS_CACHE_PATH.exists():
        cache = json.loads(NWS_CACHE_PATH.read_text())

    with connect(load_httpfs=False) as connection:
        rows = connection.execute("SELECT spot_id, payload FROM spot_features").fetchall()
        if not rows:
            raise RuntimeError("No rows in spot_features; run droneout.features first")

        spot_buckets: list[tuple[str, str]] = []
        missing_buckets: dict[str, tuple[float, float]] = {}
        for spot_id, payload_str in rows:
            data = json.loads(payload_str)
            key = bucket_key(float(data["lat"]), float(data["lon"]))
            spot_buckets.append((str(spot_id), key))
            if key not in cache and key not in missing_buckets:
                bucket_lat_str, bucket_lon_str = key.split(",")
                missing_buckets[key] = (float(bucket_lat_str), float(bucket_lon_str))

        if missing_buckets:
            log.info(
                "Querying api.weather.gov for %d new grid buckets (%d cached)...",
                len(missing_buckets),
                len(cache),
            )
            with httpx.Client(
                headers={"User-Agent": HTTP_USER_AGENT, "Accept": "application/geo+json"},
                timeout=30.0,
            ) as client:
                for key, (bucket_lat, bucket_lon) in sorted(missing_buckets.items()):
                    cache[key] = _fetch_point_grid(client, bucket_lat, bucket_lon)
            NWS_CACHE_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n")
        else:
            log.info("All %d spots resolved from cached NWS grid lookup", len(spot_buckets))

        connection.execute("DROP TABLE IF EXISTS spot_nws_grid")
        connection.execute(
            """
            CREATE TABLE spot_nws_grid (
                spot_id VARCHAR,
                office VARCHAR,
                grid_x INTEGER,
                grid_y INTEGER
            )
            """
        )
        connection.executemany(
            "INSERT INTO spot_nws_grid VALUES (?, ?, ?, ?)",
            [
                (spot_id, str(cache[key]["office"]), int(cache[key]["x"]), int(cache[key]["y"]))
                for spot_id, key in spot_buckets
            ],
        )

        unique_cells = {
            (str(cache[key]["office"]), int(cache[key]["x"]), int(cache[key]["y"]))
            for _, key in spot_buckets
        }
        summary = {
            "spots": len(spot_buckets),
            "api_lookups": len(missing_buckets),
            "unique_nws_cells": len(unique_cells),
        }
        log.info("NWS grid resolution complete: %s", summary)
        return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="Resolve NWS forecast gridpoints for spots")
    parser.add_argument("--force", action="store_true", help="Ignore cached NWS grid lookups")
    args = parser.parse_args()
    resolve_nws_grids(force=args.force)


if __name__ == "__main__":
    main()
