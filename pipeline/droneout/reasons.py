"""Deterministic plain-language reason generator for spots (Milestone M3).

Produces up to 6 concise, ordered reasons (`good`, `warn`, `bad`) shown directly
in the UI spot card.
"""

from __future__ import annotations

from droneout.config import FAA_MAX_CEILING_FT, MIN_CLEAR_RADIUS_M
from droneout.schema import Reason
from droneout.score import ScoreResult, SpotFeatures

MAX_REASONS = 6


def _hard_no_reasons(features: SpotFeatures, score_result: ScoreResult) -> list[Reason]:
    reasons = [Reason(kind="bad", text=msg) for msg in score_result.hard_no_reasons[:4]]
    if features.clear_radius_m >= MIN_CLEAR_RADIUS_M:
        diameter = round(features.clear_radius_m * 2.0)
        reasons.append(Reason(kind="warn", text=f"Open clearing ~{diameter} m across"))
    if features.faa_ceiling_ft is not None and features.faa_ceiling_ft > 0:
        reasons.append(
            Reason(kind="warn", text=f"FAA ceiling {features.faa_ceiling_ft} ft (LAANC required)")
        )
    return reasons[:MAX_REASONS]


def _space_reason(features: SpotFeatures, surface_label: str) -> Reason:
    diameter = round(features.clear_radius_m * 2.0)
    if features.clear_radius_m < 25.0:
        return Reason(kind="warn", text=f"Tight launch clearing (~{diameter} m across)")
    area = f"Open {surface_label}" if surface_label != "unknown" else "Open launch area"
    return Reason(kind="good", text=f"{area} ~{diameter} m across")


def _airspace_reason(features: SpotFeatures) -> Reason:
    if features.faa_ceiling_ft is None:
        return Reason(
            kind="good",
            text=f"Uncontrolled airspace ({FAA_MAX_CEILING_FT} ft limit, no LAANC needed)",
        )
    if features.faa_ceiling_ft >= FAA_MAX_CEILING_FT:
        return Reason(
            kind="warn",
            text=f"{FAA_MAX_CEILING_FT} ft FAA grid - LAANC authorization required",
        )
    return Reason(
        kind="bad", text=f"Low FAA ceiling ({features.faa_ceiling_ft} ft) - LAANC required"
    )


def _power_reason(features: SpotFeatures, power_subscore: float) -> Reason | None:
    if features.dist_power_line_m is not None and features.dist_power_line_m < 100.0:
        return Reason(kind="warn", text=f"Power line {round(features.dist_power_line_m)} m away")
    if features.dist_tower_m is not None and features.dist_tower_m < 60.0:
        return Reason(kind="warn", text=f"Power/comm tower {round(features.dist_tower_m)} m away")
    if power_subscore >= 0.95:
        return Reason(kind="good", text="Clear of mapped power lines (>150 m)")
    return None


def _tree_reason(features: SpotFeatures) -> Reason | None:
    if features.n_trees_50m >= 8:
        return Reason(kind="warn", text=f"{features.n_trees_50m} mapped trees within 50 m")
    if features.n_trees_50m == 0 and not features.trees_under_mapped:
        return Reason(kind="good", text="No mapped trees within 50 m")
    return None


def _building_reason(features: SpotFeatures, building_subscore: float) -> Reason | None:
    estimated_tag = " (est.)" if features.bldg_h_estimated else ""
    if features.max_bldg_h_100m >= 15.0:
        return Reason(
            kind="warn",
            text=(
                f"Tall building nearby "
                f"({features.max_bldg_h_100m:.0f} m{estimated_tag} within 100 m)"
            ),
        )
    if features.max_bldg_h_100m == 0.0:
        return Reason(kind="good", text="No buildings within 100 m")
    if building_subscore >= 0.85:
        return Reason(
            kind="good",
            text=f"Low nearby buildings (tallest {features.max_bldg_h_100m:.0f} m{estimated_tag})",
        )
    return None


def _slope_reason(features: SpotFeatures) -> Reason | None:
    if features.slope_p90_deg <= 3.0:
        return Reason(kind="good", text=f"Flat launch ground (~{features.slope_p90_deg:.1f}\u00b0)")
    if features.slope_p90_deg > 5.0:
        return Reason(
            kind="warn", text=f"Sloped launch ground (~{features.slope_p90_deg:.1f}\u00b0)"
        )
    return None


def _surface_reason(surface_subscore: float, surface_label: str) -> Reason | None:
    if surface_subscore <= 0.5:
        return Reason(kind="warn", text=f"Dusty/loose surface ({surface_label})")
    if surface_subscore <= 0.7:
        return Reason(kind="warn", text=f"Hard paved surface ({surface_label})")
    return None


def _people_reason(features: SpotFeatures) -> Reason | None:
    if not features.near_sensitive:
        return None
    joined = ", ".join(sorted(set(features.near_sensitive)))
    return Reason(kind="warn", text=f"Borders {joined} area - keep clear of crowds & homes")


def build_reasons(features: SpotFeatures, score_result: ScoreResult) -> list[Reason]:
    """Generate ordered plain-language reasons explaining a spot's rating."""
    if score_result.hard_no_reasons:
        return _hard_no_reasons(features, score_result)

    subscores = score_result.subscores
    surface_label = features.surface.replace(" (assumed)", "").replace("_", " ")
    candidates = [
        Reason(kind="good", text="FAA-recognized recreational flying site")
        if features.kind == "club_field"
        else None,
        _space_reason(features, surface_label),
        _airspace_reason(features),
        _power_reason(features, subscores.power),
        _tree_reason(features),
        _building_reason(features, subscores.buildings),
        _people_reason(features),
        _slope_reason(features),
        _surface_reason(subscores.surface, surface_label),
    ]
    positives = [reason for reason in candidates if reason is not None and reason.kind == "good"]
    negatives = [reason for reason in candidates if reason is not None and reason.kind != "good"]

    max_positives = 3 if negatives else MAX_REASONS
    selected = (
        positives[:max_positives] + negatives[: MAX_REASONS - min(len(positives), max_positives)]
    )
    if len(selected) < MAX_REASONS:
        selected.extend(positives[max_positives : max_positives + (MAX_REASONS - len(selected))])
    return selected[:MAX_REASONS]
