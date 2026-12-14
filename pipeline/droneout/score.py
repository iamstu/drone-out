"""Pure scoring, building-height estimation, hard-disqualifier, and warning logic (Milestone M3).

Kept free of I/O and geospatial library calls so every boundary condition is fast and
easy to unit-test.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from droneout.config import (
    ACTIVE_CITY,
    CLUB_FIELD_SCORE_FLOOR,
    FAA_MAX_CEILING_FT,
    MAX_LAUNCH_SLOPE_DEG,
    MIN_CLEAR_RADIUS_M,
    SCORE_WEIGHTS,
    STADIUM_TFR_RADIUS_NM,
    STADIUM_WARN_MAX_NM,
    TIER_GREAT_MIN,
    TIER_OK_MIN,
)
from droneout.schema import Amenities, NearbyPlace, SpotKind, Subscores, Tier

RESPECTFUL_CATEGORIES = frozenset(
    {
        "cemetery",
        "grave_yard",
        "religious",
        "religious_organization",
        "museum",
        "monument",
        "memorial",
    }
)

CATEGORY_LABELS: dict[str, str] = {
    "cemetery": "cemetery",
    "grave_yard": "cemetery",
    "religious": "religious center",
    "religious_organization": "religious center",
    "museum": "museum",
    "monument": "monument",
    "memorial": "memorial",
    "government_office": "government office",
    "government_department": "government office",
    "courthouse": "courthouse",
    "police_station": "police station",
    "fire_station": "fire station",
    "jail_or_prison": "correctional facility",
    "military": "military facility",
    "military_site": "military site",
    "military_base": "military base",
    "zoo": "zoo",
    "public_utility": "utility facility",
    "water_utility_provider": "water utility",
    "electric_utility_provider": "electric utility",
    "natural_gas_utility_provider": "gas utility",
    "substation": "power substation",
    "plant": "power plant",
}

GRASS_LIKE_SURFACES = frozenset(
    {
        "grass",
        "recreation_grass",
        "dirt",
        "compacted",
        "meadow",
        "grass (assumed)",
        "meadow (assumed)",
        "park grass (assumed)",
    }
)
PAVED_SURFACES = frozenset(
    {
        "paved",
        "asphalt",
        "concrete",
        "recreation_paved",
        "paving_stones",
        "concrete_plates",
        "wood",
    }
)
DUSTY_SURFACES = frozenset({"sand", "recreation_sand", "fine_gravel", "gravel", "woodchips"})


class HardNoSite(BaseModel):
    """Nearby/overlapping restricted site from Overture land_use, places, or power tables."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str  # Place/facility name shown in the no-fly reason text
    category: str  # Normalized Overture category or matched keyword
    distance_m: float  # Distance from launch point in meters (0 if overlapping)


class SpotFeatures(BaseModel):
    """Intermediate per-spot metrics computed by features.py and consumed by score.py/reasons.py."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spot_id: str
    name: str
    kind: SpotKind
    lon: float
    lat: float
    clear_radius_m: float
    open_area_m2: float
    max_bldg_h_100m: float
    bldg_h_estimated: bool
    n_trees_50m: int
    trees_under_mapped: bool
    dist_power_line_m: float | None
    dist_tower_m: float | None
    near_sensitive: list[str] = Field(default_factory=list)
    hard_no_sites: list[HardNoSite] = Field(default_factory=list)
    surface: str = "unknown"
    faa_ceiling_ft: int | None = None
    faa_airport_name: str | None = None
    federal_restriction_name: str | None = None
    stadium_event_nm: float | None = None
    stadium_name: str | None = None
    helipad_dist_m: float | None = None
    protected_name: str | None = None
    protected_class: str | None = None
    slope_deg: float = 0.0
    slope_p90_deg: float = 0.0
    elev_m: float = 0.0
    amenities: Amenities = Field(default_factory=Amenities)
    nearby_places: list[NearbyPlace] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)

    @property
    def laanc_required(self) -> bool:
        return self.faa_ceiling_ft is not None


@dataclass(frozen=True)
class ScoreResult:
    """Scoring output passed from score.py into reasons.py and export.py."""

    tier: Tier
    score: int | None  # 0-100 weighted total; None when hard_no_reasons is non-empty
    subscores: Subscores
    hard_no_reasons: list[str]
    warnings: list[str]


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def estimate_building_height(
    height: float | None,
    num_floors: int | float | None,
    footprint_area_m2: float,
) -> tuple[float, bool]:
    """Return `(height_m, is_estimated)` using real height, floors, or footprint size.

    Many Overture buildings (e.g., ~42% in Fort Collins) lack `height`; estimating from floor count
    (3.2 m/story) or footprint area avoids treating unmeasured buildings as 0 m obstacles.
    """
    if height is not None and height > 0:
        return (float(height), False)
    if num_floors is not None and num_floors > 0:
        return (round(float(num_floors) * 3.2, 1), True)
    if footprint_area_m2 < 250.0:  # Typical single-story house / shed
        return (5.0, True)
    if footprint_area_m2 < 1000.0:  # Small multi-story / commercial building
        return (8.0, True)
    return (12.0, True)  # Large commercial / institutional footprint


def _is_banned_protected(name: str | None, protected_class: str | None) -> str | None:
    """Return hard-no reason if the spot sits inside a banned protected area."""
    if not name and not protected_class:
        return None
    label = name or "Protected Area"
    lower_name, lower_class = label.lower(), (protected_class or "").lower()
    # Check state parks first: Overture tags some (e.g. McKinney Falls) as national_park
    if (
        lower_class == "state_park"
        or "state park" in lower_name
        or "state recreation area" in lower_name
    ):
        return f"Inside {label}. State Parks prohibit drones outside designated model fields."
    if (
        lower_class == "national_park"
        or "national recreation area" in lower_name
        or "national monument" in lower_name
        or "presidio" in lower_name
    ):
        return f"Inside {label}. National Park Service lands prohibit recreational drones."
    if "natural area" in lower_name:
        note = (
            ACTIVE_CITY.natural_area_ban_note
            or "Protected natural area - recreational drones restricted."
        )
        return f"Inside {label}. {note}"
    if "open space" in lower_name or lower_class == "nature_reserve":
        return f"Inside {label}. Protected natural/open space - recreational drones restricted."
    return None


def _format_hard_no_sites(sites: list[HardNoSite]) -> list[str]:
    reasons: list[str] = []
    seen: set[tuple[str, str]] = set()
    for site in sites:
        key = (site.name.lower(), site.category)
        if key in seen:
            continue
        seen.add(key)
        category_label = CATEGORY_LABELS.get(site.category, site.category.replace("_", " "))
        message = (
            f"No-fly zone: {site.name} ({category_label}). Respectful/sensitive site."
            if site.category in RESPECTFUL_CATEGORIES
            else f"No-fly zone: near {site.name} ({category_label}). Restricted/sensitive facility."
        )
        reasons.append(message)
    return reasons


def evaluate_hard_no(features: SpotFeatures) -> list[str]:
    """Return all disqualifying hard-no reasons for a spot (empty if flyable)."""
    reasons: list[str] = []
    if features.faa_ceiling_ft == 0:
        airport = features.faa_airport_name or "nearby airport"
        reasons.append(f"FAA limit is 0 ft here (near {airport}). No recreational flights.")
    if features.federal_restriction_name:
        reasons.append(f"{features.federal_restriction_name}: federal no-drone zone.")
    # FAA-recognized club flying fields are explicitly designated for model aircraft
    if features.kind == "club_field":
        return reasons
    protected_reason = _is_banned_protected(features.protected_name, features.protected_class)
    if protected_reason:
        reasons.append(protected_reason)
    reasons.extend(_format_hard_no_sites(features.hard_no_sites))
    if features.slope_p90_deg > MAX_LAUNCH_SLOPE_DEG:
        reasons.append(f"Ground too steep to launch (~{features.slope_p90_deg:.1f}\u00b0).")
    return reasons


def _airspace_subscore(ceiling_ft: int | None) -> float:
    if ceiling_ft is None:
        return 1.0
    if ceiling_ft >= FAA_MAX_CEILING_FT:
        return 0.9
    if ceiling_ft >= 200:
        return 0.6
    if ceiling_ft >= 100:
        return 0.3
    return 0.0


def _surface_subscore(surface: str) -> float:
    surface_name = surface.lower()
    if surface_name in GRASS_LIKE_SURFACES:
        return 1.0
    if surface_name in DUSTY_SURFACES:
        return 0.5
    if surface_name in PAVED_SURFACES:
        return 0.7
    return 0.8


def _people_subscore(near_sensitive: list[str]) -> float:
    if "school" in near_sensitive or "hospital" in near_sensitive:
        return 0.2
    if "residential" in near_sensitive:
        return 0.5
    return 1.0


def compute_subscores(features: SpotFeatures) -> Subscores:
    """Compute clamped 0-1 subscores for every weighted factor in config.SCORE_WEIGHTS."""
    # Linear ramps between practical minimum and "as good as it gets" saturation points
    open_score = clamp01(
        (features.clear_radius_m - MIN_CLEAR_RADIUS_M) / (65.0 - MIN_CLEAR_RADIUS_M)
    )  # 130 m diameter saturates at 1.0
    # Missing data != clear: cap unmapped tree areas at cautious neutral (0.6) instead of 1.0
    trees_score = 0.6 if features.trees_under_mapped else clamp01(1.0 - features.n_trees_50m / 25.0)
    power_line_score = (
        1.0
        if features.dist_power_line_m is None
        else clamp01((features.dist_power_line_m - 25.0) / (150.0 - 25.0))
    )
    tower_score = (
        1.0
        if features.dist_tower_m is None
        else clamp01((features.dist_tower_m - 10.0) / (80.0 - 10.0))
    )
    buildings_score = clamp01(1.0 - (features.max_bldg_h_100m - 8.0) / (30.0 - 8.0))
    slope_score = clamp01(1.0 - (features.slope_p90_deg - 2.0) / (10.0 - 2.0))
    return Subscores(
        open=round(open_score, 3),
        trees=round(trees_score, 3),
        power=round(min(power_line_score, tower_score), 3),
        buildings=round(buildings_score, 3),
        people=round(_people_subscore(features.near_sensitive), 3),
        airspace=round(_airspace_subscore(features.faa_ceiling_ft), 3),
        slope=round(slope_score, 3),
        surface=round(_surface_subscore(features.surface), 3),
    )


def _stadium_warning(features: SpotFeatures) -> str | None:
    if features.stadium_event_nm is None:
        return None
    stadium = features.stadium_name or "stadium"
    # FAA stadium TFR covers 3.0 NM; +0.5 NM buffer accounts for typical consumer VLOS range
    if features.stadium_event_nm <= STADIUM_TFR_RADIUS_NM:
        return (
            f"Inside {stadium} {STADIUM_TFR_RADIUS_NM:.0f} NM event zone - "
            "no-fly during major events (1 h before to 1 h after)."
        )
    if features.stadium_event_nm <= STADIUM_WARN_MAX_NM:
        return (
            f"Near {stadium} event boundary ({features.stadium_event_nm:.1f} NM) - "
            "stay clear toward the stadium on game days."
        )
    return None


def compute_warnings(features: SpotFeatures, hard_no_reasons: list[str]) -> list[str]:
    """Return non-disqualifying safety and data-quality warnings for the spot card."""
    warnings: list[str] = []
    if features.faa_ceiling_ft is not None and features.faa_ceiling_ft > 0:
        airport = features.faa_airport_name or "controlled airspace"
        warnings.append(
            f"Controlled airspace ({features.faa_ceiling_ft} ft ceiling near {airport}) "
            "- LAANC authorization required."
        )
    stadium_warning = _stadium_warning(features)
    if stadium_warning:
        warnings.append(stadium_warning)
    if features.helipad_dist_m is not None and features.helipad_dist_m < 1000.0:
        warnings.append(
            f"Helipad {round(features.helipad_dist_m)} m away - watch and yield to helicopters."
        )
    if features.protected_name and not _is_banned_protected(
        features.protected_name, features.protected_class
    ):
        warnings.append(
            f"Overlaps {features.protected_name} - check local land-manager drone rules."
        )
    if features.bldg_h_estimated and features.max_bldg_h_100m > 0 and not hard_no_reasons:
        warnings.append("Nearby building height estimated (missing height value in Overture).")
    if features.trees_under_mapped and not hard_no_reasons:
        warnings.append(
            "Few mapped trees nearby - tree data may be incomplete here; inspect on arrival."
        )
    return warnings


def _tier_for_score(total: int) -> Tier:
    if total >= TIER_GREAT_MIN:
        return "great"
    if total >= TIER_OK_MIN:
        return "ok"
    return "poor"


def score_spot(features: SpotFeatures) -> ScoreResult:
    """Compute subscores, hard-no disqualifiers, numeric score, tier, and warnings."""
    subscores = compute_subscores(features)
    hard_no = evaluate_hard_no(features)
    warnings = compute_warnings(features, hard_no)
    if hard_no:
        return ScoreResult("nofly", None, subscores, hard_no, warnings)

    weighted_sum = sum(
        SCORE_WEIGHTS[factor] * getattr(subscores, factor) for factor in SCORE_WEIGHTS
    )
    # FAA-recognized model aircraft flying sites always receive at least a Great floor
    score_floor = CLUB_FIELD_SCORE_FLOOR if features.kind == "club_field" else 0
    total = max(score_floor, min(100, round(weighted_sum)))
    return ScoreResult(_tier_for_score(total), total, subscores, [], warnings)
