"""Read USGS 3DEP 1/3 arc-second DEM windows and compute 10 m UTM slope raster (Milestone M1).

Computes all 1°x1° USGS 3DEP tiles intersecting the working area (Fort Collins crosses
the -105° meridian, so both `n41w106` and `n41w105` are read), fetches only the clipped
windows via HTTP range requests, mosaics them, and writes projected elevation (`dem_utm.tif`)
and slope (`slope_utm.tif`) under `pipeline/data/work/`.
"""

from __future__ import annotations

import argparse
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
    CITY_BBOX_WGS84,
    METRIC_CRS,
    RAW_DIR,
    USGS_DEM_URL_TEMPLATE,
    WORK_DIR,
)

log = logging.getLogger(__name__)

RAW_DEM_PATH = RAW_DIR / "dem_wgs84.tif"
DEM_META_PATH = RAW_DIR / "dem_meta.json"
DEM_UTM_PATH = WORK_DIR / "dem_utm.tif"
SLOPE_UTM_PATH = WORK_DIR / "slope_utm.tif"
TARGET_RES_M = 10.0  # Matches native USGS 1/3 arc-second (~10 m) grid spacing
NODATA_VAL = -9999.0


def tiles_for_bbox(bbox: tuple[float, float, float, float]) -> list[str]:
    """Return sorted USGS 1°x1° tile names (e.g. `n41w106`) covering a WGS84 bbox.

    USGS names each tile by its northwest corner: `n{ceil(lat)}w{abs(floor(lon))}`.
    """
    x0, y0, x1, y1 = bbox
    lat_min = math.floor(y0)
    lat_max = math.floor(y1)
    lon_min = math.floor(x0)
    lon_max = math.floor(x1)
    tiles: list[str] = []
    for lat in range(lat_min, lat_max + 1):
        lat_north = lat + 1
        ns = "n" if lat_north >= 0 else "s"
        for lon in range(lon_min, lon_max + 1):
            ew = "w" if lon < 0 else "e"
            tiles.append(f"{ns}{abs(lat_north):02d}{ew}{abs(lon):03d}")
    return tiles


def _get_working_bbox() -> tuple[float, float, float, float]:
    meta_path = RAW_DIR / "overture_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        bbox = meta.get("working_area_bbox_wgs84")
        if bbox and len(bbox) == 4:
            return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    return CITY_BBOX_WGS84


def compute_slope_deg(elev: np.ndarray, pixel_size_m: float, nodata: float) -> np.ndarray:
    """Compute terrain slope in degrees from a 2D elevation array in meters."""
    valid = np.isfinite(elev) & (elev != nodata)
    if not np.any(valid):
        raise ValueError("Elevation array contains no valid cells")

    filled = np.where(valid, elev.astype(np.float64), np.nan)
    dz_dy, dz_dx = np.gradient(filled, pixel_size_m, pixel_size_m)
    slope = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))
    out = np.where(np.isfinite(slope), slope, nodata).astype(np.float32)
    return out


def _download_dem_mosaic(bbox: tuple[float, float, float, float], out_path: Path) -> list[str]:
    x0, y0, x1, y1 = bbox
    pad = 0.01  # ~1 km padding so reprojection & gradient edges are clean
    padded = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    tiles = tiles_for_bbox(padded)
    log.info("Reading USGS 3DEP tiles %s for bbox %s via HTTP range...", tiles, padded)

    env_opts = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    }
    tile_paths: list[Path] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.Env(**env_opts):
        for tile in tiles:
            url = USGS_DEM_URL_TEMPLATE.format(tile=tile)
            log.info("  Reading tile %s (%s)...", tile, url)
            with rasterio.open(url) as src:
                b = src.bounds
                ix0 = max(padded[0], b.left)
                iy0 = max(padded[1], b.bottom)
                ix1 = min(padded[2], b.right)
                iy1 = min(padded[3], b.top)
                if ix0 >= ix1 or iy0 >= iy1:
                    continue
                window = from_bounds(ix0, iy0, ix1, iy1, src.transform)
                window = window.round_offsets().round_lengths()
                data = src.read(1, window=window)
                if data.size == 0:
                    continue
                win_transform = src.window_transform(window)
                profile = src.profile.copy()
                profile.update(
                    driver="GTiff",
                    height=data.shape[0],
                    width=data.shape[1],
                    transform=win_transform,
                    compress="deflate",
                )
                tile_path = RAW_DIR / f"dem_{tile}.tif"
                with rasterio.open(tile_path, "w", **profile) as dst:
                    dst.write(data, 1)
                tile_paths.append(tile_path)

    if not tile_paths:
        raise RuntimeError(f"No USGS DEM pixels read for tiles {tiles}")

    srcs = [rasterio.open(p) for p in tile_paths]
    try:
        mosaic, mosaic_transform = merge(srcs)
        profile = srcs[0].profile.copy()
        profile.update(
            height=mosaic.shape[1],
            width=mosaic.shape[2],
            transform=mosaic_transform,
            compress="deflate",
        )
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(mosaic)
    finally:
        for s in srcs:
            s.close()

    return tiles


def _project_and_slope(
    raw_path: Path, dem_utm_path: Path, slope_utm_path: Path
) -> dict[str, float]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raw_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, METRIC_CRS, src.width, src.height, *src.bounds, resolution=TARGET_RES_M
        )
        dst_profile = src.profile.copy()
        dst_profile.update(
            crs=METRIC_CRS,
            transform=transform,
            width=width,
            height=height,
            dtype="float32",
            nodata=NODATA_VAL,
            compress="deflate",
        )
        elev_utm = np.full((height, width), NODATA_VAL, dtype=np.float32)
        reproject(
            source=rasterio.band(src, 1),
            destination=elev_utm,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=transform,
            dst_crs=METRIC_CRS,
            dst_nodata=NODATA_VAL,
            resampling=Resampling.bilinear,
        )

    slope_utm = compute_slope_deg(elev_utm, TARGET_RES_M, NODATA_VAL)

    with rasterio.open(dem_utm_path, "w", **dst_profile) as dst:
        dst.write(elev_utm, 1)
    with rasterio.open(slope_utm_path, "w", **dst_profile) as dst:
        dst.write(slope_utm, 1)

    valid_e = elev_utm[elev_utm != NODATA_VAL]
    valid_s = slope_utm[slope_utm != NODATA_VAL]
    return {
        "width": int(width),
        "height": int(height),
        "elev_min_m": round(float(valid_e.min()), 1),
        "elev_max_m": round(float(valid_e.max()), 1),
        "slope_median_deg": round(float(np.median(valid_s)), 2),
        "slope_p95_deg": round(float(np.percentile(valid_s, 95)), 2),
        "slope_max_deg": round(float(valid_s.max()), 1),
    }


def fetch_dem(*, force: bool = False) -> dict[str, float]:
    """Download/clip USGS 3DEP DEM tiles and generate 10 m UTM elevation + slope rasters."""
    if not force and DEM_UTM_PATH.exists() and SLOPE_UTM_PATH.exists() and DEM_META_PATH.exists():
        meta = json.loads(DEM_META_PATH.read_text())
        log.info("Using cached DEM & slope rasters: %s", meta["stats"])
        return meta["stats"]

    bbox = _get_working_bbox()
    tiles = tiles_for_bbox(bbox)
    if force or not RAW_DEM_PATH.exists():
        tiles = _download_dem_mosaic(bbox, RAW_DEM_PATH)

    stats = _project_and_slope(RAW_DEM_PATH, DEM_UTM_PATH, SLOPE_UTM_PATH)
    meta = {
        "tiles": tiles,
        "crs": METRIC_CRS,
        "resolution_m": TARGET_RES_M,
        "fetched_at_utc": datetime.now(UTC).isoformat(),
        "stats": stats,
    }
    DEM_META_PATH.write_text(json.dumps(meta, indent=2) + "\n")
    log.info("DEM + slope ready: %s", stats)
    return stats


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Fetch USGS 3DEP DEM and compute slope")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    fetch_dem(force=args.force)


if __name__ == "__main__":
    main()
