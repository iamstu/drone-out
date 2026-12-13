"""Ground-truth spot overrides loader and applier (Stretch #3).

Reads `pipeline/overrides.json` so confirmed pilot reports (e.g., locked gates,
new "No Drones" park signage, construction) can flip a spot to `nofly` or attach
a verified warning note on the next offline pipeline build - with zero backend.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from droneout.config import OVERRIDES_PATH
from droneout.reasons import MAX_REASONS
from droneout.schema import Reason, SpotProps


class SpotOverride(BaseModel):
    """One ground-truth pilot override keyed by deterministic SpotProps.id."""

    model_config = ConfigDict(extra="forbid")

    spot_id: str = Field(description="Target spot ID from spots.geojson.")
    force_nofly: bool = Field(
        default=False,
        description="If true, forces tier='nofly', score=None, and prepends note as a bad reason.",
    )
    note: str = Field(min_length=1, description="Verified ground-truth note shown to pilots.")
    reported_at: str = Field(description="ISO date (YYYY-MM-DD) when the report was confirmed.")


class OverridesFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = ""
    overrides: list[SpotOverride] = Field(default_factory=list)


def load_overrides(path: Path = OVERRIDES_PATH) -> dict[str, SpotOverride]:
    """Load and validate `overrides.json`, returning a map keyed by spot_id."""
    if not path.exists():
        return {}
    parsed = OverridesFile.model_validate(json.loads(path.read_text()))
    return {override.spot_id: override for override in parsed.overrides}


def apply_override(props: SpotProps, override: SpotOverride) -> SpotProps:
    """Return an updated SpotProps copy with the verified ground-truth override applied."""
    text = f"Verified pilot report ({override.reported_at}): {override.note}"
    if override.force_nofly:
        reasons = [Reason(kind="bad", text=text), *props.reasons][:MAX_REASONS]
        return props.model_copy(
            update={
                "tier": "nofly",
                "score": None,
                "reasons": reasons,
            }
        )
    warnings = [text, *props.warnings]
    return props.model_copy(update={"warnings": warnings})
