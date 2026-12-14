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
                "protected_name": "Golden Gate National Recreation Area",
                "protected_class": "national_park",
            },
            "National Park Service",
        ),
        (
            {
                "protected_name": "Candlestick Point State Recreation Area",
                "protected_class": "protected",
            },
            "State Parks",
        ),
        (
            {
                "protected_name": "McKinney Falls State Park",
                "protected_class": "national_park",
            },
            "State Parks",
        ),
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


def test_additional_score_and_warning_branches() -> None:
    # Open space ban + duplicate hard_no_sites deduplication
    dup_site = HardNoSite(name="Grandview Cemetery", category="cemetery", distance_m=0.0)
    banned = score_spot(
        _base_spot(
            protected_name="Horsetooth Open Space",
            protected_class="open_space",
            hard_no_sites=[dup_site, dup_site],
            faa_ceiling_ft=200,
        )
    )
    assert banned.tier == "nofly"
    assert len(banned.hard_no_reasons) == 2  # open space + deduplicated cemetery
    hard_reasons = build_reasons(
        _base_spot(
            protected_name="Horsetooth Open Space",
            protected_class="open_space",
            hard_no_sites=[dup_site, dup_site],
            faa_ceiling_ft=200,
        ),
        banned,
    )
    assert any("LAANC required" in reason.text for reason in hard_reasons)
    assert any("Open clearing" in reason.text for reason in hard_reasons)

    # All non-disqualifying warning types and intermediate subscore bands
    mixed_spot = _base_spot(
        clear_radius_m=48.0,
        faa_ceiling_ft=200,
        faa_airport_name="Northern Colorado Rgnl",
        stadium_event_nm=4.0,  # > 3.5 NM -> no stadium warning
        helipad_dist_m=450.0,
        protected_name="Regional Recreation District",
        protected_class="recreation",
        bldg_h_estimated=True,
        max_bldg_h_100m=16.0,
        trees_under_mapped=True,
        n_trees_50m=10,
        dist_power_line_m=70.0,
        dist_tower_m=40.0,
        near_sensitive=["residential"],
        surface="asphalt",
        slope_p90_deg=6.2,
    )
    mixed_result = score_spot(mixed_spot)
    assert mixed_result.tier == "ok"
    assert any("Controlled airspace" in w for w in mixed_result.warnings)
    assert any("Helipad" in w for w in mixed_result.warnings)
    assert any("Overlaps Regional Recreation District" in w for w in mixed_result.warnings)
    assert any("building height estimated" in w for w in mixed_result.warnings)
    assert any("Few mapped trees" in w for w in mixed_result.warnings)
    assert not any("stadium" in w.lower() for w in mixed_result.warnings)

    # Check remaining subscore bands (400 ft ceiling, unknown surface, <100 ft ceiling)
    assert compute_subscores(_base_spot(faa_ceiling_ft=400, surface="unknown")).airspace == 0.9
    assert compute_subscores(_base_spot(faa_ceiling_ft=400, surface="unknown")).surface == 0.8
    assert compute_subscores(_base_spot(faa_ceiling_ft=50)).airspace == 0.0


def test_reason_builder_branches_across_factors() -> None:
    # 400 ft LAANC, tower warning, mid trees, zero buildings, mid slope, dusty surface, sensitive
    spot_a = _base_spot(
        faa_ceiling_ft=400,
        dist_power_line_m=120.0,
        dist_tower_m=40.0,
        n_trees_50m=3,
        max_bldg_h_100m=0.0,
        slope_p90_deg=4.0,
        surface="sand",
        near_sensitive=["residential", "school"],
    )
    reasons_a = build_reasons(spot_a, score_spot(spot_a))
    texts_a = [reason.text for reason in reasons_a]
    assert any("400 ft FAA grid" in text for text in texts_a)
    assert any("Power/comm tower" in text for text in texts_a)
    assert any("Dusty/loose surface" in text for text in texts_a)
    assert any("Borders residential, school" in text for text in texts_a)

    # Low FAA ceiling, close power line, >=8 trees, tall building, steep-ish slope, paved surface
    spot_b = _base_spot(
        faa_ceiling_ft=100,
        dist_power_line_m=50.0,
        dist_tower_m=120.0,
        n_trees_50m=12,
        max_bldg_h_100m=20.0,
        bldg_h_estimated=True,
        slope_p90_deg=7.5,
        surface="asphalt",
    )
    reasons_b = build_reasons(spot_b, score_spot(spot_b))
    texts_b = [reason.text for reason in reasons_b]
    assert any("Low FAA ceiling" in text for text in texts_b)
    assert any("Power line 50 m away" in text for text in texts_b)
    assert any("12 mapped trees" in text for text in texts_b)
    assert any("Tall building nearby" in text for text in texts_b)
    assert any("Sloped launch ground" in text for text in texts_b)

    # Neutral power (120 m, no tower) & moderate building (12 m) -> omitted without error
    spot_c = _base_spot(
        dist_power_line_m=120.0,
        dist_tower_m=120.0,
        max_bldg_h_100m=12.0,
        surface="asphalt",
    )
    reasons_c = build_reasons(spot_c, score_spot(spot_c))
    assert any("Hard paved surface" in reason.text for reason in reasons_c)
    assert len(reasons_c) <= MAX_REASONS
