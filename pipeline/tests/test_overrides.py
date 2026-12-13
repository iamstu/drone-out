"""Unit tests for ground-truth spot overrides (`pipeline/overrides.json`)."""

from __future__ import annotations

import json
from pathlib import Path

from droneout.overrides import SpotOverride, apply_override, load_overrides
from droneout.schema import Amenities, NwsGrid, Reason, SpotProps, Subscores


def _sample_props() -> SpotProps:
    return SpotProps(
        id="foco-demo-1",
        name="City Park",
        kind="park",
        tier="great",
        score=95,
        subscores=Subscores(
            open=1.0,
            trees=1.0,
            power=1.0,
            buildings=0.9,
            people=0.8,
            airspace=1.0,
            slope=1.0,
            surface=1.0,
        ),
        reasons=[Reason(kind="good", text="Open grass ~137 m across")],
        warnings=[],
        clearRadiusM=68.5,
        maxBldgH100m=5.0,
        bldgHEstimated=False,
        nTrees50m=0,
        surface="grass",
        laancRequired=False,
        slopeDeg=1.0,
        slopeP90Deg=1.1,
        elevM=1525.0,
        amenities=Amenities(),
        nwsGrid=NwsGrid(office="BOU", x=63, y=100),
        sourceIds=["src-1"],
    )


def test_apply_override_force_nofly() -> None:
    ov = SpotOverride(
        spot_id="foco-demo-1",
        force_nofly=True,
        note="Temporary construction fencing closes field",
        reported_at="2026-12-11",
    )
    updated = apply_override(_sample_props(), ov)
    assert updated.tier == "nofly"
    assert updated.score is None
    assert updated.reasons[0].kind == "bad"
    assert "Temporary construction fencing" in updated.reasons[0].text


def test_apply_override_warning_note_only() -> None:
    ov = SpotOverride(
        spot_id="foco-demo-1",
        force_nofly=False,
        note="Soccer leagues active Saturday mornings",
        reported_at="2026-12-11",
    )
    updated = apply_override(_sample_props(), ov)
    assert updated.tier == "great"
    assert updated.score == 95
    assert any("Soccer leagues active" in w for w in updated.warnings)


def test_load_overrides_from_file(tmp_path: Path) -> None:
    p = tmp_path / "overrides.json"
    p.write_text(
        json.dumps(
            {
                "description": "test",
                "overrides": [
                    {
                        "spot_id": "foco-demo-1",
                        "force_nofly": True,
                        "note": "No drones sign posted",
                        "reported_at": "2026-12-11",
                    }
                ],
            }
        )
    )
    loaded = load_overrides(p)
    assert "foco-demo-1" in loaded
    assert loaded["foco-demo-1"].force_nofly is True
    assert load_overrides(tmp_path / "does-not-exist.json") == {}
