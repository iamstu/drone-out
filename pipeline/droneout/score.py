"""Pure scoring, building-height estimation, hard-disqualifier, and warning logic (Milestone M3).

Kept free of I/O and geospatial library calls so every boundary condition is fast and
easy to unit-test.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from droneout.config import (
    MAX_LAUNCH_SLOPE_DEG,
    SCORE_WEIGHTS,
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


@dataclass(frozen=True)
class HardNoSite:
    """Nearby/overlapping restricted site from Overture land_use, places, or power tables."""

    name: str  # Place/facility name shown in the no-fly reason text
    category: str  # Normalized Overture category or matched keyword
    distance_m: float  # Distance from launch point in meters (0 if overlapping)


@dataclass(frozen=True)
class SpotFeatures:
    """Intermediate per-spot metrics computed by features.py and consumed by score.py/reasons.py."""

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
    near_sensitive: list[str] = field(default_factory=list)
    hard_no_sites: list[HardNoSite] = field(default_factory=list)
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
    amenities: Amenities = field(default_factory=Amenities)
    nearby_places: list[NearbyPlace] = field(default_factory=list)
    source_ids: list[str] = field(default_factory=list)

    @property
    def laanc_required(self) -> bool:
        return self.faa_ceiling_ft is not None


@dataclass(frozen=True)
class ScoreResult:
    """Scoring output passed from score.py into reasons.py and export.py."""

    tier: Tier
    score: int | None  # 0–100 weighted total; None when hard_no_reasons is non-empty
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

    ~42% of Fort Collins buildings lack `height` in Overture; estimating from floor count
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
    low_name = label.lower()
    low_cls = (protected_class or "").lower()

    if low_cls == "state_park" or "state park" in low_name:
        return (
            f"Inside {label}. Colorado State Parks prohibit drones outside designated model fields."
        )
    if "natural area" in low_name:
        return f"Inside {label}. Fort Collins bans drones in Natural Areas (Muni Code §23-193)."
    if "open space" in low_name or low_cls in ("nature_reserve", "national_park"):
        return f"Inside {label}. Protected natural/open space — recreational drones restricted."
    return None


def evaluate_hard_no(f: SpotFeatures) -> list[str]:
    """Return all disqualifying hard-no reasons for a spot (empty if flyable)."""
    reasons: list[str] = []

    if f.faa_ceiling_ft == 0:
        airport = f.faa_airport_name or "nearby airport"
        reasons.append(f"FAA limit is 0 ft here (near {airport}). No recreational flights.")

    if f.federal_restriction_name:
        reasons.append(f"{f.federal_restriction_name}: federal no-drone zone.")

    # FAA-recognized club flying fields are explicitly designated for model aircraft
    if f.kind == "club_field":
        return reasons

    prot_reason = _is_banned_protected(f.protected_name, f.protected_class)
    if prot_reason:
        reasons.append(prot_reason)

    seen_sites: set[tuple[str, str]] = set()
    for site in f.hard_no_sites:
        key = (site.name.lower(), site.category)
        if key in seen_sites:
            continue
        seen_sites.add(key)
        cat_label = CATEGORY_LABELS.get(site.category, site.category.replace("_", " "))
        if site.category in RESPECTFUL_CATEGORIES:
            reasons.append(f"No-fly zone: {site.name} ({cat_label}). Respectful/sensitive site.")
        else:
            reasons.append(
                f"No-fly zone: near {site.name} ({cat_label}). Restricted/sensitive facility."
            )

    if f.slope_p90_deg > MAX_LAUNCH_SLOPE_DEG:
        reasons.append(f"Ground too steep to launch (≈{f.slope_p90_deg:.1f}°).")

    return reasons


def compute_subscores(f: SpotFeatures) -> Subscores:
    """Compute clamped 0–1 subscores for every weighted factor in config.SCORE_WEIGHTS."""
    # Linear ramps between practical minimum and "as good as it gets" saturation points
    open_s = clamp01((f.clear_radius_m - 12.0) / (65.0 - 12.0))  # 130 m diameter saturates at 1.0
    # Missing data != clear: cap unmapped tree areas at cautious neutral (0.6) instead of 1.0
    trees_s = 0.6 if f.trees_under_mapped else clamp01(1.0 - f.n_trees_50m / 25.0)

    line_s = (
        1.0
        if f.dist_power_line_m is None
        else clamp01((f.dist_power_line_m - 25.0) / (150.0 - 25.0))
    )
    tower_s = 1.0 if f.dist_tower_m is None else clamp01((f.dist_tower_m - 10.0) / (80.0 - 10.0))
    power_s = min(line_s, tower_s)

    buildings_s = clamp01(1.0 - (f.max_bldg_h_100m - 8.0) / (30.0 - 8.0))  # <=8 m (2-story) = 1.0

    if "school" in f.near_sensitive or "hospital" in f.near_sensitive:
        people_s = 0.2
    elif "residential" in f.near_sensitive:
        people_s = 0.5
    else:
        people_s = 1.0

    if f.faa_ceiling_ft is None:
        airspace_s = 1.0
    elif f.faa_ceiling_ft >= 400:
        airspace_s = 0.9
    elif f.faa_ceiling_ft >= 200:
        airspace_s = 0.6
    elif f.faa_ceiling_ft >= 100:
        airspace_s = 0.3
    else:
        airspace_s = 0.0

    slope_s = clamp01(1.0 - (f.slope_p90_deg - 2.0) / (10.0 - 2.0))

    surf = f.surface.lower()
    if surf in GRASS_LIKE_SURFACES:
        surface_s = 1.0
    elif surf in DUSTY_SURFACES:
        surface_s = 0.5
    elif surf in PAVED_SURFACES:
        surface_s = 0.7
    else:
        surface_s = 0.8

    return Subscores(
        open=round(open_s, 3),
        trees=round(trees_s, 3),
        power=round(power_s, 3),
        buildings=round(buildings_s, 3),
        people=round(people_s, 3),
        airspace=round(airspace_s, 3),
        slope=round(slope_s, 3),
        surface=round(surface_s, 3),
    )


def compute_warnings(f: SpotFeatures, hard_no_reasons: list[str]) -> list[str]:
    """Return non-disqualifying safety and data-quality warnings for the spot card."""
    warnings: list[str] = []

    if f.faa_ceiling_ft is not None and f.faa_ceiling_ft > 0:
        airport = f.faa_airport_name or "controlled airspace"
        warnings.append(
            f"Controlled airspace ({f.faa_ceiling_ft} ft ceiling near {airport}) "
            "— LAANC authorization required."
        )

    if f.stadium_event_nm is not None:
        stadium = f.stadium_name or "stadium"
        # FAA stadium TFR covers 3.0 NM; +0.5 NM buffer accounts for typical consumer VLOS range
        if f.stadium_event_nm <= 3.0:
            warnings.append(
                f"Inside {stadium} 3 NM event zone — no-fly during major events "
                "(1 h before to 1 h after)."
            )
        elif f.stadium_event_nm <= 3.5:
            warnings.append(
                f"Near {stadium} event boundary ({f.stadium_event_nm:.1f} NM) — "
                "stay clear toward the stadium on game days."
            )

    if f.helipad_dist_m is not None and f.helipad_dist_m < 1000.0:
        warnings.append(
            f"Helipad {int(round(f.helipad_dist_m))} m away — watch and yield to helicopters."
        )

    if f.protected_name and not _is_banned_protected(f.protected_name, f.protected_class):
        warnings.append(f"Overlaps {f.protected_name} — check local land-manager drone rules.")

    if f.bldg_h_estimated and f.max_bldg_h_100m > 0 and not hard_no_reasons:
        warnings.append("Nearby building height estimated (missing height value in Overture).")

    if f.trees_under_mapped and not hard_no_reasons:
        warnings.append(
            "Few mapped trees nearby — tree data may be incomplete here; inspect on arrival."
        )

    return warnings


def score_spot(f: SpotFeatures) -> ScoreResult:
    """Compute subscores, hard-no disqualifiers, numeric score, tier, and warnings."""
    subscores = compute_subscores(f)
    hard_no = evaluate_hard_no(f)
    warnings = compute_warnings(f, hard_no)

    if hard_no:
        return ScoreResult(
            tier="nofly",
            score=None,
            subscores=subscores,
            hard_no_reasons=hard_no,
            warnings=warnings,
        )

    if f.kind == "club_field":
        # FAA-recognized model aircraft flying sites always receive at least a Great floor
        raw = sum(SCORE_WEIGHTS[k] * getattr(subscores, k) for k in SCORE_WEIGHTS)
        total = max(85, min(100, round(raw)))
    else:
        raw = sum(SCORE_WEIGHTS[k] * getattr(subscores, k) for k in SCORE_WEIGHTS)
        total = max(0, min(100, round(raw)))

    if total >= TIER_GREAT_MIN:
        tier: Tier = "great"
    elif total >= TIER_OK_MIN:
        tier = "ok"
    else:
        tier = "poor"

    return ScoreResult(
        tier=tier,
        score=total,
        subscores=subscores,
        hard_no_reasons=[],
        warnings=warnings,
    )
