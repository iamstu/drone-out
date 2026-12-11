"""Unit tests for M3 scoring, hard-no rules, warnings, reasons, and NWS bucketing."""

from __future__ import annotations

import pytest

from droneout.nws_grid import bucket_key
from droneout.reasons import MAX_REASONS, build_reasons
from droneout.score import (
    HardNoSite,
    SpotFeatures,
    compute_subscores,
    estimate_building_height,
    score_spot,
)


def _base_spot(**overrides: object) -> SpotFeatures:
    defaults: dict[str, object] = {
        "spot_id": "foco-test-1",
        "name": "Test Park",
        "kind": "park",
        "lon": -105.08,
        "lat": 40.58,
        "clear_radius_m": 65.0,
        "open_area_m2": 20_000.0,
        "max_bldg_h_100m": 6.0,
        "bldg_h_estimated": False,
        "n_trees_50m": 0,
        "trees_under_mapped": False,
        "dist_power_line_m": 200.0,
        "dist_tower_m": 150.0,
        "surface": "grass",
        "slope_deg": 1.0,
        "slope_p90_deg": 1.5,
        "elev_m": 1525.0,
        "source_ids": ["src-1"],
    }
    defaults.update(overrides)
    return SpotFeatures(**defaults)  # type: ignore[arg-type]


def test_estimate_building_height_rules() -> None:
    assert estimate_building_height(14.5, 3, 200.0) == (14.5, False)
    assert estimate_building_height(None, 3, 200.0) == (9.6, True)
    assert estimate_building_height(None, None, 180.0) == (5.0, True)
    assert estimate_building_height(None, None, 500.0) == (8.0, True)
    assert estimate_building_height(None, None, 1500.0) == (12.0, True)


def test_ideal_spot_scores_100_great() -> None:
    spot = _base_spot()
    res = score_spot(spot)
    assert res.tier == "great"
    assert res.score == 100
    assert res.hard_no_reasons == []
    assert res.warnings == []

    reasons = build_reasons(spot, res)
    assert 1 <= len(reasons) <= MAX_REASONS
    assert all(r.kind == "good" for r in reasons)


def test_subscore_boundaries_clamped() -> None:
    worst = _base_spot(
        clear_radius_m=10.0,
        n_trees_50m=40,
        dist_power_line_m=20.0,
        dist_tower_m=5.0,
        max_bldg_h_100m=50.0,
        near_sensitive=["school"],
        faa_ceiling_ft=100,
        slope_p90_deg=10.0,
        surface="sand",
    )
    sub = compute_subscores(worst)
    assert sub.open == 0.0
    assert sub.trees == 0.0
    assert sub.power == 0.0
    assert sub.buildings == 0.0
    assert sub.people == 0.2
    assert sub.airspace == 0.3
    assert sub.slope == 0.0
    assert sub.surface == 0.5

    res = score_spot(worst)
    assert res.tier == "poor"
    assert res.score is not None and res.score < 50


@pytest.mark.parametrize(
    ("overrides", "expected_substr"),
    [
        ({"faa_ceiling_ft": 0, "faa_airport_name": "Northern Colorado Rgnl"}, "0 ft"),
        ({"federal_restriction_name": "NSR Zone"}, "federal no-drone zone"),
        (
            {"protected_name": "Pineridge Natural Area", "protected_class": "nature_reserve"},
            "23-193",
        ),
        ({"protected_name": "Lory State Park", "protected_class": "state_park"}, "State Parks"),
        (
            {
                "hard_no_sites": [
                    HardNoSite(name="Grandview Cemetery", category="cemetery", distance_m=0.0)
                ]
            },
            "Respectful/sensitive site",
        ),
        (
            {
                "hard_no_sites": [
                    HardNoSite(name="City Hall", category="government_office", distance_m=30.0)
                ]
            },
            "Restricted/sensitive facility",
        ),
        ({"slope_p90_deg": 12.4}, "too steep"),
    ],
)
def test_hard_no_rules(overrides: dict[str, object], expected_substr: str) -> None:
    spot = _base_spot(**overrides)
    res = score_spot(spot)
    assert res.tier == "nofly"
    assert res.score is None
    assert any(expected_substr in r for r in res.hard_no_reasons)

    reasons = build_reasons(spot, res)
    assert reasons[0].kind == "bad"
    assert expected_substr in reasons[0].text


def test_stadium_two_tier_warnings() -> None:
    inside = score_spot(_base_spot(stadium_event_nm=2.1, stadium_name="Canvas Stadium"))
    assert any("3 NM event zone" in w for w in inside.warnings)

    edge = score_spot(_base_spot(stadium_event_nm=3.3, stadium_name="Canvas Stadium"))
    assert any("event boundary" in w for w in edge.warnings)

    far = score_spot(_base_spot(stadium_event_nm=None))
    assert not any("Canvas Stadium" in w for w in far.warnings)


def test_club_field_stays_flyable_unless_federal_ban() -> None:
    club = _base_spot(
        name="FoCo FPV - McConnell Raceway",
        kind="club_field",
        clear_radius_m=30.0,
        protected_name="Some Reserve",
        protected_class="nature_reserve",
    )
    res = score_spot(club)
    assert res.tier == "great"
    assert res.score is not None and res.score >= 85

    banned_club = _base_spot(kind="club_field", faa_ceiling_ft=0)
    assert score_spot(banned_club).tier == "nofly"


def test_nws_bucket_key_deduplicates_nearby_points() -> None:
    k1 = bucket_key(40.581, -105.081)
    k2 = bucket_key(40.584, -105.084)
    k3 = bucket_key(40.620, -105.081)
    assert k1 == k2
    assert k1 != k3


def test_under_mapped_trees_do_not_receive_full_clear_score() -> None:
    mapped = compute_subscores(_base_spot(n_trees_50m=0, trees_under_mapped=False))
    unmapped = compute_subscores(_base_spot(n_trees_50m=0, trees_under_mapped=True))
    assert mapped.trees == 1.0
    assert unmapped.trees == 0.6
