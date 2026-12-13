"""Read USGS 3DEP 1/3 arc-second DEM windows and compute 10 m UTM slope raster (Milestone M1).

Computes all 1x1 deg USGS 3DEP tiles intersecting the working area (Fort Collins crosses
the -105 deg meridian, so both `n41w106` and `n41w105` are read), fetches only the clipped
windows via HTTP range requests, mosaics them, and writes projected elevation (`dem_utm.tif`)
and slope (`slope_utm.tif`) under `pipeline/data/work/`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rasterio.windows import from_bounds

from droneout.config import (
    LOG_FORMAT,
    METRIC_CRS,
    RAW_DIR,
    USGS_DEM_URL_TEMPLATE,
    WORK_DIR,
)
from droneout.db import get_working_bbox

log = logging.getLogger(__name__)

RAW_DEM_PATH = RAW_DIR / "dem_wgs84.tif"
DEM_META_PATH = RAW_DIR / "dem_meta.json"
DEM_UTM_PATH = WORK_DIR / "dem_utm.tif"
SLOPE_UTM_PATH = WORK_DIR / "slope_utm.tif"
TARGET_RES_M = 10.0  # Matches native USGS 1/3 arc-second (~10 m) grid spacing
NODATA_VAL = -9999.0


def tiles_for_bbox(bbox: tuple[float, float, float, float]) -> list[str]:
    """Return sorted USGS 1x1 deg tile names (e.g. `n41w106`) covering a WGS84 bbox.

    USGS names each tile by its northwest corner: `n{ceil(lat)}w{abs(floor(lon))}`.
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    lat_min = math.floor(min_lat)
    lat_max = math.floor(max_lat)
    lon_min = math.floor(min_lon)
    lon_max = math.floor(max_lon)
    tiles: list[str] = []
    for lat in range(lat_min, lat_max + 1):
        lat_north = lat + 1
        lat_hemisphere = "n" if lat_north >= 0 else "s"
        for lon in range(lon_min, lon_max + 1):
            lon_hemisphere = "w" if lon < 0 else "e"
            tiles.append(f"{lat_hemisphere}{abs(lat_north):02d}{lon_hemisphere}{abs(lon):03d}")
    return tiles


def compute_slope_deg(elevation_m: np.ndarray, pixel_size_m: float, nodata: float) -> np.ndarray:
    """Compute terrain slope in degrees from a 2D elevation array in meters."""
    valid_mask = np.isfinite(elevation_m) & (elevation_m != nodata)
    if not np.any(valid_mask):
        raise ValueError("Elevation array contains no valid cells")

    filled_elevation = np.where(valid_mask, elevation_m.astype(np.float64), np.nan)
    gradient_y, gradient_x = np.gradient(filled_elevation, pixel_size_m, pixel_size_m)
    slope_degrees = np.degrees(np.arctan(np.hypot(gradient_x, gradient_y)))
    return np.where(np.isfinite(slope_degrees), slope_degrees, nodata).astype(np.float32)


def _download_dem_mosaic(bbox: tuple[float, float, float, float], output_path: Path) -> list[str]:
    min_lon, min_lat, max_lon, max_lat = bbox
    pad_deg = 0.01  # ~1 km padding so reprojection & gradient edges are clean
    padded_bbox = (min_lon - pad_deg, min_lat - pad_deg, max_lon + pad_deg, max_lat + pad_deg)
    tiles = tiles_for_bbox(padded_bbox)
    log.info("Reading USGS 3DEP tiles %s for bbox %s via HTTP range...", tiles, padded_bbox)

    gdal_env_options = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    }
    tile_paths: list[Path] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.Env(**gdal_env_options):
        for tile in tiles:
            url = USGS_DEM_URL_TEMPLATE.format(tile=tile)
            log.info("  Reading tile %s (%s)...", tile, url)
            with rasterio.open(url) as remote_dataset:
                tile_bounds = remote_dataset.bounds
                clip_min_lon = max(padded_bbox[0], tile_bounds.left)
                clip_min_lat = max(padded_bbox[1], tile_bounds.bottom)
                clip_max_lon = min(padded_bbox[2], tile_bounds.right)
                clip_max_lat = min(padded_bbox[3], tile_bounds.top)
                if clip_min_lon >= clip_max_lon or clip_min_lat >= clip_max_lat:
                    continue
                raster_window = from_bounds(
                    clip_min_lon, clip_min_lat, clip_max_lon, clip_max_lat, remote_dataset.transform
                )
                raster_window = raster_window.round_offsets().round_lengths()
                elevation_band = remote_dataset.read(1, window=raster_window)
                if elevation_band.size == 0:
                    continue
                window_transform = remote_dataset.window_transform(raster_window)
                profile = remote_dataset.profile.copy()
                profile.update(
                    driver="GTiff",
                    height=elevation_band.shape[0],
                    width=elevation_band.shape[1],
                    transform=window_transform,
                    compress="deflate",
                )
                tile_path = RAW_DIR / f"dem_{tile}.tif"
                with rasterio.open(tile_path, "w", **profile) as output_dataset:
                    output_dataset.write(elevation_band, 1)
                tile_paths.append(tile_path)

    if not tile_paths:
        raise RuntimeError(f"No USGS DEM pixels read for tiles {tiles}")

    with contextlib.ExitStack() as stack:
        tile_datasets = [stack.enter_context(rasterio.open(path)) for path in tile_paths]
        mosaic, mosaic_transform = merge(tile_datasets)
        profile = tile_datasets[0].profile.copy()
        profile.update(
            height=mosaic.shape[1],
            width=mosaic.shape[2],
            transform=mosaic_transform,
            compress="deflate",
        )
        with rasterio.open(output_path, "w", **profile) as output_dataset:
            output_dataset.write(mosaic)

    return tiles


def _project_and_slope(
    raw_path: Path, dem_utm_path: Path, slope_utm_path: Path
) -> dict[str, float]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raw_path) as source_dataset:
        transform, width, height = calculate_default_transform(
            source_dataset.crs,
            METRIC_CRS,
            source_dataset.width,
            source_dataset.height,
            *source_dataset.bounds,
            resolution=TARGET_RES_M,
        )
        output_profile = source_dataset.profile.copy()
        output_profile.update(
            crs=METRIC_CRS,
            transform=transform,
            width=width,
            height=height,
            dtype="float32",
            nodata=NODATA_VAL,
            compress="deflate",
        )
        elevation_utm = np.full((height, width), NODATA_VAL, dtype=np.float32)
        reproject(
            source=rasterio.band(source_dataset, 1),
            destination=elevation_utm,
            src_transform=source_dataset.transform,
            src_crs=source_dataset.crs,
            src_nodata=source_dataset.nodata,
            dst_transform=transform,
            dst_crs=METRIC_CRS,
            dst_nodata=NODATA_VAL,
            resampling=Resampling.bilinear,
        )

    slope_utm = compute_slope_deg(elevation_utm, TARGET_RES_M, NODATA_VAL)

    with rasterio.open(dem_utm_path, "w", **output_profile) as output_dataset:
        output_dataset.write(elevation_utm, 1)
    with rasterio.open(slope_utm_path, "w", **output_profile) as output_dataset:
        output_dataset.write(slope_utm, 1)

    valid_elevation = elevation_utm[elevation_utm != NODATA_VAL]
    valid_slope = slope_utm[slope_utm != NODATA_VAL]
    return {
        "width": int(width),
        "height": int(height),
        "elev_min_m": round(float(valid_elevation.min()), 1),
        "elev_max_m": round(float(valid_elevation.max()), 1),
        "slope_median_deg": round(float(np.median(valid_slope)), 2),
        "slope_p95_deg": round(float(np.percentile(valid_slope, 95)), 2),
        "slope_max_deg": round(float(valid_slope.max()), 1),
    }


def fetch_dem(*, force: bool = False) -> dict[str, float]:
    """Download/clip USGS 3DEP DEM tiles and generate 10 m UTM elevation + slope rasters."""
    if not force and DEM_UTM_PATH.exists() and SLOPE_UTM_PATH.exists() and DEM_META_PATH.exists():
        metadata = json.loads(DEM_META_PATH.read_text())
        log.info("Using cached DEM & slope rasters: %s", metadata["stats"])
        return metadata["stats"]

    bbox = get_working_bbox()
    tiles = tiles_for_bbox(bbox)
    if force or not RAW_DEM_PATH.exists():
        tiles = _download_dem_mosaic(bbox, RAW_DEM_PATH)

    stats = _project_and_slope(RAW_DEM_PATH, DEM_UTM_PATH, SLOPE_UTM_PATH)
    metadata = {
        "tiles": tiles,
        "crs": METRIC_CRS,
        "resolution_m": TARGET_RES_M,
        "fetched_at_utc": datetime.now(UTC).isoformat(),
        "stats": stats,
    }
    DEM_META_PATH.write_text(json.dumps(metadata, indent=2) + "\n")
    log.info("DEM + slope ready: %s", stats)
    return stats


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="Fetch USGS 3DEP DEM and compute slope")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_dem(force=args.force)


if __name__ == "__main__":
    main()
