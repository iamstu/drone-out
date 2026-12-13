"""Extract Fort Collins PMTiles from Overture global tiles (Milestone M4).

Uses the `pmtiles` CLI to pull only tiles intersecting the Fort Collins map extent
from Overture's public S3 PMTiles archives into `web/public/data/tiles/`.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess

from droneout.config import LOG_FORMAT, OVERTURE_PMTILES_PREFIX, WEB_DATA_DIR

log = logging.getLogger(__name__)

# Generous visual extent covering Fort Collins, Horsetooth, Laporte, and Wellington club fields
BASEMAP_BBOX = (-105.28, 40.38, -104.88, 40.78)
# Max zoom 14 matches Overture's published PMTiles native max zoom
BASEMAP_THEMES: tuple[tuple[str, int], ...] = (
    ("base", 14),
    ("buildings", 14),
    ("transportation", 14),
)
TILES_DIR = WEB_DATA_DIR / "tiles"


def fetch_basemap(*, force: bool = False) -> dict[str, float]:
    """Extract regional Overture PMTiles for the web basemap."""
    pmtiles_bin = shutil.which("pmtiles")
    if not pmtiles_bin:
        raise RuntimeError("`pmtiles` CLI not found on PATH. Install via `brew install pmtiles`.")

    TILES_DIR.mkdir(parents=True, exist_ok=True)
    bbox_str = ",".join(str(v) for v in BASEMAP_BBOX)
    sizes_mb: dict[str, float] = {}

    for theme, maxzoom in BASEMAP_THEMES:
        out_path = TILES_DIR / f"{theme}.pmtiles"
        if not force and out_path.exists() and out_path.stat().st_size > 0:
            size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
            sizes_mb[theme] = size_mb
            log.info("Using cached %s (%.2f MB)", out_path.name, size_mb)
            continue

        src_url = f"{OVERTURE_PMTILES_PREFIX}/{theme}.pmtiles"
        log.info("Extracting %s (maxzoom=%d, bbox=%s)...", theme, maxzoom, bbox_str)
        cmd = [
            pmtiles_bin,
            "extract",
            src_url,
            str(out_path),
            f"--bbox={bbox_str}",
            f"--maxzoom={maxzoom}",
            "--overfetch=0.05",
        ]
        subprocess.run(cmd, check=True)
        size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
        sizes_mb[theme] = size_mb
        log.info("  -> %s (%.2f MB)", out_path.name, size_mb)

    total_mb = round(sum(sizes_mb.values()), 2)
    log.info("Basemap extract complete: %s (total %.2f MB)", sizes_mb, total_mb)
    return sizes_mb


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="Extract Fort Collins Overture PMTiles")
    parser.add_argument("--force", action="store_true", help="Re-extract even if cached")
    args = parser.parse_args()
    fetch_basemap(force=args.force)


if __name__ == "__main__":
    main()
