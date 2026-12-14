"""Central configuration for the Drone Out pipeline.

All tunable buffers, weights, thresholds, and pinned data versions live here.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CityConfig:
    """City-specific geospatial configuration for the offline pipeline."""

    slug: str
    name: str
    state: str
    display_name: str
    id_prefix: str
    bbox_wgs84: tuple[float, float, float, float]  # (xmin, ymin, xmax, ymax)
    working_area_buffer_m: float
    metric_crs: str
    center: tuple[float, float]  # (lon, lat)
    default_zoom: float
    fallback_elev_m: float
    natural_area_ban_note: str | None = None


CITIES: dict[str, CityConfig] = {
    "foco": CityConfig(
        slug="foco",
        name="Fort Collins",
        state="CO",
        display_name="Fort Collins, CO",
        id_prefix="foco",
        bbox_wgs84=(-105.16, 40.47, -104.98, 40.65),
        working_area_buffer_m=1500.0,
        metric_crs="EPSG:32613",  # UTM Zone 13N
        center=(-105.075, 40.565),
        default_zoom=11.6,
        fallback_elev_m=1525.0,
        natural_area_ban_note="Fort Collins bans drones in Natural Areas (Muni Code Sec. 23-193).",
    ),
    "sf": CityConfig(
        slug="sf",
        name="San Francisco",
        state="CA",
        display_name="San Francisco, CA",
        id_prefix="sf",
        # Peninsula + Treasure Island bbox; excludes offshore Farallon Islands
        bbox_wgs84=(-122.52, 37.705, -122.355, 37.835),
        working_area_buffer_m=500.0,
        metric_crs="EPSG:32610",  # UTM Zone 10N
        center=(-122.435, 37.765),
        default_zoom=12.0,
        fallback_elev_m=30.0,
    ),
    "austin": CityConfig(
        slug="austin",
        name="Austin",
        state="TX",
        display_name="Austin, TX",
        id_prefix="austin",
        # Central Austin bbox: downtown, Zilker, UT/DKR, KAUS, McKinney Falls, and Mueller
        bbox_wgs84=(-97.80, 30.18, -97.65, 30.36),
        working_area_buffer_m=500.0,
        metric_crs="EPSG:32614",  # UTM Zone 14N
        center=(-97.743, 30.275),
        default_zoom=11.8,
        fallback_elev_m=150.0,
    ),
}

DEFAULT_CITY_SLUG = "foco"
ACTIVE_CITY_SLUG = os.environ.get("DRONEOUT_CITY", DEFAULT_CITY_SLUG)
if ACTIVE_CITY_SLUG not in CITIES:
    raise ValueError(f"Unknown DRONEOUT_CITY={ACTIVE_CITY_SLUG!r}; choose from {sorted(CITIES)}")
ACTIVE_CITY = CITIES[ACTIVE_CITY_SLUG]

# Paths (default city reuses top-level data/raw & data/work; additional cities isolate by slug)
PIPELINE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PIPELINE_DIR.parent
DATA_DIR = PIPELINE_DIR / "data"
RAW_DIR = (
    DATA_DIR / "raw"
    if ACTIVE_CITY.slug == DEFAULT_CITY_SLUG
    else DATA_DIR / "raw" / ACTIVE_CITY.slug
)
WORK_DIR = (
    DATA_DIR / "work"
    if ACTIVE_CITY.slug == DEFAULT_CITY_SLUG
    else DATA_DIR / "work" / ACTIVE_CITY.slug
)
WEB_DATA_ROOT = REPO_ROOT / "web" / "public" / "data"
WEB_DATA_DIR = WEB_DATA_ROOT / ACTIVE_CITY.slug
DUCKDB_PATH = WORK_DIR / "droneout.ddb"
OVERRIDES_PATH = PIPELINE_DIR / "overrides.json"

# Pinned Overture Maps release
OVERTURE_RELEASE = "2026-11-18.0"
OVERTURE_S3_PREFIX = f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}"
OVERTURE_PMTILES_PREFIX = (
    f"https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/{OVERTURE_RELEASE}"
)

# Logging
LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"

# Active city aliases
CITY_NAME = ACTIVE_CITY.name
CITY_BBOX_WGS84 = ACTIVE_CITY.bbox_wgs84
CITY_ID_PREFIX = ACTIVE_CITY.id_prefix
CITY_FALLBACK_ELEV_M = ACTIVE_CITY.fallback_elev_m
WORKING_AREA_BUFFER_M = ACTIVE_CITY.working_area_buffer_m
METRIC_CRS = ACTIVE_CITY.metric_crs
EXPORT_CRS = "EPSG:4326"
NM_TO_METERS = 1852.0
FEET_TO_METERS = 0.3048

# External data endpoints
FAA_ARCGIS_BASE = "https://services6.arcgis.com/ssFJjBXIUyZDrSYZ/arcgis/rest/services"
USGS_DEM_URL_TEMPLATE = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
    "{tile}/USGS_13_{tile}.tif"
)
NWS_API_BASE = "https://api.weather.gov"
HTTP_USER_AGENT = "(DroneOut-Pipeline, https://github.com/iamstu/drone-out)"

# Obstacle exclusion buffers (meters) - judgment calls for safe takeoff/landing & GPS/VLOS clearance
OBSTACLE_BUFFERS_M: dict[str, float] = {
    "building": 10.0,  # Avoid roof turbulence and GPS multipath near walls
    "tree_point": 6.0,  # Typical mature crown radius around an OSM trunk point
    "forest_area": 5.0,
    "power_line": 25.0,  # Hard-to-see wires + EM compass interference margin
    "power_tower": 10.0,
    "comm_tower": 50.0,  # RF interference + guy-wire setback
    "major_road": 30.0,  # FAA restricts sustained flight over moving vehicles
    "minor_road": 10.0,
    "footway": 3.0,
    "water": 5.0,
    "playground": 15.0,  # Setback from children / bystanders
}

# Candidate geometry thresholds
MIN_CLEAR_RADIUS_M = 12.0  # ~24 m diameter minimum comfortable takeoff/landing clearing
MULTI_SPOT_AREA_THRESHOLD_M2 = 40_000.0  # 4 ha; split large parks into multiple spaced spots
MAX_SPOTS_PER_POLYGON = 3

# Scoring weights (must sum to 100) - openly stated judgment calls shown in the About panel
SCORE_WEIGHTS: dict[str, int] = {
    "open": 30,
    "trees": 15,
    "power": 15,
    "buildings": 10,
    "people": 10,
    "airspace": 10,
    "slope": 5,
    "surface": 5,
}

# Tier cutoffs & airspace constants
TIER_GREAT_MIN = 75
TIER_OK_MIN = 50
CLUB_FIELD_SCORE_FLOOR = 85  # FAA-recognized club sites always receive at least a Great floor
FAA_MAX_CEILING_FT = 400  # Standard recreational AGL ceiling under 49 U.S.C. Sec. 44809
STADIUM_TFR_RADIUS_NM = 3.0  # FAA stadium event TFR radius (1 h before to 1 h after)
STADIUM_WARN_MAX_NM = 3.5  # 3.0 NM FAA event TFR + 0.5 NM consumer VLOS buffer
# >10 deg ground tilt risks prop strikes or tip-overs during consumer-drone takeoff/landing
MAX_LAUNCH_SLOPE_DEG = 10.0

# Hard-no proximity buffers (m) shared by context indexing and per-spot queries
HARD_NO_DEFAULT_BUFFER_M = 50.0
CRIT_POWER_BUFFER_M = 75.0
HARD_POI_SEARCH_RADIUS_M = 100.0
CRITICAL_POWER_CLASSES: tuple[str, ...] = ("substation", "plant")
AMENITY_CLASSES: tuple[str, ...] = ("toilets", "drinking_water", "parking")

# Hard-no sensitive place categories (Overture `places.basic_category`) and exclusion radius (m)
HARD_NO_PLACE_BUFFERS_M: dict[str, float] = {
    # Respectful / cultural / civic
    "religious_organization": 50.0,
    "museum": 50.0,
    "monument": 50.0,
    # Government & emergency
    "government_office": 50.0,
    "government_department": 50.0,
    "courthouse": 50.0,
    "police_station": 50.0,
    "fire_station": 50.0,
    # Security / restricted / wildlife / critical infrastructure
    # Note: Overture `public_utility` is excluded because it mostly contains junk/dumpster services;
    # real substations & power plants are enforced via Overture `infrastructure`.
    "jail_or_prison": 100.0,
    "military_site": 100.0,
    "military_base": 100.0,
    "zoo": 100.0,
    "water_utility_provider": 75.0,
    "electric_utility_provider": 75.0,
    "natural_gas_utility_provider": 75.0,
}

# Keywords in place/land_use names or taxonomy that trigger a hard-no (e.g., memorials of any kind)
HARD_NO_NAME_KEYWORDS: tuple[str, ...] = (
    "memorial",
    "monument",
    "cemetery",
)

# Soft-penalty sensitive place categories (privacy / crowds)
SOFT_SENSITIVE_PLACE_CATEGORIES: tuple[str, ...] = (
    "elementary_school",
    "middle_school",
    "high_school",
    "hospital",
)

# Nearby post-flight spots from Overture Places (strict confidence/open filter to avoid POI noise)
NEARBY_PLACE_CATEGORIES: dict[str, str] = {
    "coffee_shop": "Coffee shop",
    "cafe": "Cafe",
    "restaurant": "Restaurant",
    "casual_eatery": "Eatery",
    "brewery": "Brewery",
    "arts_crafts_and_hobby_store": "Hobby shop",
}
NEARBY_PLACE_MIN_CONFIDENCE = 0.85  # Filters low-confidence & miscategorized Overture POIs
NEARBY_PLACE_RADIUS_M = 600.0  # ~7-minute walk from launch spot
NEARBY_PLACE_MAX_COUNT = 3
EXCLUDED_NEARBY_NAME_PATTERNS: tuple[str, ...] = ("ATM", "Bank", "School", "LLC")
