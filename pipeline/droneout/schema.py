"""Pydantic models for Drone Out GeoJSON output.

Run `python -m droneout.schema` to print the JSON Schema used to generate
TypeScript types in `web/src/types/spot.ts`.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["great", "ok", "poor", "nofly"]
SpotKind = Literal["park", "club_field"]
ReasonKind = Literal["good", "warn", "bad"]


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ReasonKind
    text: str


class Subscores(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open: float = Field(ge=0.0, le=1.0)
    trees: float = Field(ge=0.0, le=1.0)
    power: float = Field(ge=0.0, le=1.0)
    buildings: float = Field(ge=0.0, le=1.0)
    people: float = Field(ge=0.0, le=1.0)
    airspace: float = Field(ge=0.0, le=1.0)
    slope: float = Field(ge=0.0, le=1.0)
    surface: float = Field(ge=0.0, le=1.0)


class Amenities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    toilet: int | None = None
    water: int | None = None
    parking: int | None = None


class NwsGrid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    office: str
    x: int
    y: int


class SpotProps(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    kind: SpotKind
    tier: Tier
    score: int | None = Field(default=None, ge=0, le=100)
    subscores: Subscores
    reasons: list[Reason]
    warnings: list[str]
    clearRadiusM: float = Field(ge=0.0)
    maxBldgH100m: float = Field(ge=0.0)
    bldgHEstimated: bool
    nTrees50m: int = Field(ge=0)
    distPowerLineM: float | None = Field(default=None, ge=0.0)
    distTowerM: float | None = Field(default=None, ge=0.0)
    surface: str
    faaCeilingFt: int | None = Field(default=None, ge=0)
    laancRequired: bool
    stadiumEventNm: float | None = Field(default=None, ge=0.0)
    slopeDeg: float = Field(ge=0.0)
    slopeP90Deg: float = Field(ge=0.0)
    elevM: float
    amenities: Amenities
    nwsGrid: NwsGrid
    sourceIds: list[str]


class PointGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Point"] = "Point"
    coordinates: list[float] = Field(min_length=2, max_length=2)


class SpotFeature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: SpotProps


class SpotFeatureCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[SpotFeature]


if __name__ == "__main__":
    print(json.dumps(SpotFeatureCollection.model_json_schema(), indent=2))
