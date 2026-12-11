"""Central configuration for the Drone Out pipeline.

All tunable buffers, weights, thresholds, and pinned data versions live here.
"""

from pathlib import Path

# Paths
PIPELINE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PIPELINE_DIR.parent
DATA_DIR = PIPELINE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
WORK_DIR = DATA_DIR / "work"
WEB_DATA_DIR = REPO_ROOT / "web" / "public" / "data"
DUCKDB_PATH = WORK_DIR / "droneout.ddb"
OVERRIDES_PATH = PIPELINE_DIR / "overrides.json"

# Pinned Overture Maps release
OVERTURE_RELEASE = "2026-11-18.0"
OVERTURE_S3_PREFIX = f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}"
OVERTURE_PMTILES_PREFIX = (
    f"https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/{OVERTURE_RELEASE}"
)

# Target city: Fort Collins, CO
CITY_NAME = "Fort Collins"
CITY_BBOX_WGS84 = (-105.16, 40.47, -104.98, 40.65)  # (xmin, ymin, xmax, ymax)
WORKING_AREA_BUFFER_M = 1500.0
CLUB_FIELD_SEARCH_RADIUS_M = 20_000.0
METRIC_CRS = "EPSG:32613"  # UTM Zone 13N
EXPORT_CRS = "EPSG:4326"

# External data endpoints
FAA_ARCGIS_BASE = "https://services6.arcgis.com/ssFJjBXIUyZDrSYZ/arcgis/rest/services"
USGS_DEM_URL_TEMPLATE = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
    "{tile}/USGS_13_{tile}.tif"
)
NWS_API_BASE = "https://api.weather.gov"
HTTP_USER_AGENT = "(DroneOut-Pipeline, contact@example.com)"

# Obstacle exclusion buffers (meters) — judgment calls for safe takeoff/landing & GPS/VLOS clearance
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

# Scoring weights (must sum to 100) — openly stated judgment calls shown in the About panel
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

# Tier cutoffs
TIER_GREAT_MIN = 75
TIER_OK_MIN = 50
# >10° ground tilt risks prop strikes or tip-overs during consumer-drone takeoff/landing
MAX_LAUNCH_SLOPE_DEG = 10.0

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
    "cafe": "Café",
    "restaurant": "Restaurant",
    "casual_eatery": "Eatery",
    "brewery": "Brewery",
    "arts_crafts_and_hobby_store": "Hobby shop",
}
NEARBY_PLACE_MIN_CONFIDENCE = 0.85  # Filters low-confidence & miscategorized Overture POIs
NEARBY_PLACE_RADIUS_M = 600.0  # ~7-minute walk from launch spot
NEARBY_PLACE_MAX_COUNT = 3
