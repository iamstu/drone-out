"""Deterministic plain-language reason generator for spots (Milestone M3).

Produces up to 6 concise, ordered reasons (`good`, `warn`, `bad`) shown directly
in the UI spot card.
"""

from __future__ import annotations

from droneout.schema import Reason
from droneout.score import ScoreResult, SpotFeatures

MAX_REASONS = 6


def build_reasons(f: SpotFeatures, result: ScoreResult) -> list[Reason]:
    """Generate ordered plain-language reasons explaining a spot's rating."""
    if result.hard_no_reasons:
        reasons = [Reason(kind="bad", text=msg) for msg in result.hard_no_reasons[:4]]
        if f.clear_radius_m >= 12.0:
            diameter = int(round(f.clear_radius_m * 2.0))
            reasons.append(Reason(kind="warn", text=f"Open clearing ~{diameter} m across"))
        if f.faa_ceiling_ft is not None and f.faa_ceiling_ft > 0:
            reasons.append(
                Reason(kind="warn", text=f"FAA ceiling {f.faa_ceiling_ft} ft (LAANC required)")
            )
        return reasons[:MAX_REASONS]

    positives: list[Reason] = []
    negatives: list[Reason] = []
    s = result.subscores

    # Club field highlight
    if f.kind == "club_field":
        positives.append(Reason(kind="good", text="FAA-recognized recreational flying site"))

    # Open space & surface
    diameter = int(round(f.clear_radius_m * 2.0))
    surf_label = f.surface.replace(" (assumed)", "").replace("_", " ")
    if f.clear_radius_m >= 25.0:
        if surf_label != "unknown":
            positives.append(Reason(kind="good", text=f"Open {surf_label} ~{diameter} m across"))
        else:
            positives.append(Reason(kind="good", text=f"Open launch area ~{diameter} m across"))
    else:
        negatives.append(Reason(kind="warn", text=f"Tight launch clearing (~{diameter} m across)"))

    # Airspace
    if f.faa_ceiling_ft is None:
        positives.append(
            Reason(kind="good", text="Uncontrolled airspace (400 ft limit, no LAANC needed)")
        )
    elif f.faa_ceiling_ft >= 400:
        negatives.append(Reason(kind="warn", text="400 ft FAA grid — LAANC authorization required"))
    else:
        negatives.append(
            Reason(kind="bad", text=f"Low FAA ceiling ({f.faa_ceiling_ft} ft) — LAANC required")
        )

    # Power lines & towers
    if f.dist_power_line_m is not None and f.dist_power_line_m < 100.0:
        negatives.append(
            Reason(kind="warn", text=f"Power line {int(round(f.dist_power_line_m))} m away")
        )
    elif f.dist_tower_m is not None and f.dist_tower_m < 60.0:
        negatives.append(
            Reason(kind="warn", text=f"Power/comm tower {int(round(f.dist_tower_m))} m away")
        )
    elif s.power >= 0.95:
        positives.append(Reason(kind="good", text="Clear of mapped power lines (>150 m)"))

    # Trees
    if f.n_trees_50m >= 8:
        negatives.append(Reason(kind="warn", text=f"{f.n_trees_50m} mapped trees within 50 m"))
    elif f.n_trees_50m == 0 and not f.trees_under_mapped:
        positives.append(Reason(kind="good", text="No mapped trees within 50 m"))

    # Nearby buildings
    est = " (est.)" if f.bldg_h_estimated else ""
    if f.max_bldg_h_100m >= 15.0:
        negatives.append(
            Reason(
                kind="warn",
                text=f"Tall building nearby ({f.max_bldg_h_100m:.0f} m{est} within 100 m)",
            )
        )
    elif f.max_bldg_h_100m == 0.0:
        positives.append(Reason(kind="good", text="No buildings within 100 m"))
    elif s.buildings >= 0.85:
        positives.append(
            Reason(
                kind="good",
                text=f"Low nearby buildings (tallest {f.max_bldg_h_100m:.0f} m{est})",
            )
        )

    # People & privacy
    if f.near_sensitive:
        joined = ", ".join(sorted(set(f.near_sensitive)))
        negatives.append(
            Reason(kind="warn", text=f"Borders {joined} area — keep clear of crowds & homes")
        )

    # Slope
    if f.slope_p90_deg <= 3.0:
        positives.append(Reason(kind="good", text=f"Flat launch ground (≈{f.slope_p90_deg:.1f}°)"))
    elif f.slope_p90_deg > 5.0:
        negatives.append(
            Reason(kind="warn", text=f"Sloped launch ground (≈{f.slope_p90_deg:.1f}°)")
        )

    # Dusty or hard surface
    if s.surface <= 0.5:
        negatives.append(Reason(kind="warn", text=f"Dusty/loose surface ({surf_label})"))
    elif s.surface <= 0.7:
        negatives.append(Reason(kind="warn", text=f"Hard paved surface ({surf_label})"))

    # Balance positives and negatives cleanly up to MAX_REASONS
    selected: list[Reason] = []
    pos_cap = 3 if negatives else MAX_REASONS
    selected.extend(positives[:pos_cap])
    remaining = MAX_REASONS - len(selected)
    selected.extend(negatives[:remaining])
    if len(selected) < MAX_REASONS:
        selected.extend(positives[pos_cap : pos_cap + (MAX_REASONS - len(selected))])

    return selected[:MAX_REASONS]
