"""Pydantic models for Drone Out GeoJSON output.

Run `python -m droneout.schema` to print the JSON Schema used to generate
TypeScript types (including JSDoc field descriptions) in `web/src/types/spot.ts`.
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

    kind: ReasonKind = Field(description="Severity badge shown in SpotSheet (good, warn, or bad).")
    text: str = Field(
        description="Plain-language explanation generated offline by droneout.reasons."
    )


class Subscores(BaseModel):
    """Normalized 0-1 factor scores from droneout.score; weighted by config.SCORE_WEIGHTS."""

    model_config = ConfigDict(extra="forbid")

    open: float = Field(ge=0.0, le=1.0, description="Clear launch radius scaled over 12-65 m.")
    trees: float = Field(
        ge=0.0, le=1.0, description="Tree clearance within 50 m (0 at >=25 mapped trees)."
    )
    power: float = Field(
        ge=0.0, le=1.0, description="Worst of power-line (25-150 m) and tower (10-80 m) clearance."
    )
    buildings: float = Field(
        ge=0.0, le=1.0, description="Tallest building within 100 m scaled over 8-30 m."
    )
    people: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Setback from sensitive land use: 1.0 none, 0.5 residential, 0.2 school/hospital."
        ),
    )
    airspace: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "FAA ceiling score: 1.0 uncontrolled, 0.9 at 400 ft, 0.6 at 200 ft, 0.3 at 100 ft."
        ),
    )
    slope: float = Field(
        ge=0.0, le=1.0, description="90th-percentile launch slope scaled over 2-10 deg."
    )
    surface: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Ground surface quality: 1.0 grass/dirt, 0.8 unknown, 0.7 paved, 0.5 sand/gravel."
        ),
    )


class Amenities(BaseModel):
    """Nearest Overture infrastructure amenities within 800 m of launch point (meters)."""

    model_config = ConfigDict(extra="forbid")

    toilet: int | None = Field(default=None, description="Meters to nearest mapped public toilet.")
    water: int | None = Field(
        default=None, description="Meters to nearest drinking water fountain."
    )
    parking: int | None = Field(default=None, description="Meters to nearest mapped parking area.")


class NearbyPlace(BaseModel):
    """High-confidence open Overture Place within 600 m for post-flight stops."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="Place primary name from Overture Places.")
    category: str = Field(description="Human-readable category label (e.g. Coffee shop, Brewery).")
    distanceM: int = Field(ge=0, description="Straight-line distance from launch point in meters.")


class NwsGrid(BaseModel):
    """Pre-resolved NOAA/NWS grid cell from api.weather.gov/points; queried live in browser."""

    model_config = ConfigDict(extra="forbid")

    office: str = Field(description="NWS Weather Forecast Office code (e.g. BOU for Boulder/FoCo).")
    x: int = Field(description="NWS forecast grid X index.")
    y: int = Field(description="NWS forecast grid Y index.")


class SpotProps(BaseModel):
    """Pre-computed launch spot properties exported to web/public/data/<city>/spots.geojson."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Deterministic hash of parent Overture IDs, launch index, and XY.")
    name: str = Field(
        description="Park/area name from Overture land_use, nearby Places, or nearest road."
    )
    kind: SpotKind = Field(
        description="'park' from Overture open space or 'club_field' from FAA fixed sites."
    )
    tier: Tier = Field(description="Rating tier driving map marker color, icon, and filter pills.")
    score: int | None = Field(
        default=None, ge=0, le=100, description="Weighted 0-100 suitability score; null when nofly."
    )
    subscores: Subscores = Field(description="Per-factor 0-1 breakdown from droneout.score.")
    reasons: list[Reason] = Field(
        description="Up to 6 ordered reasons shown directly in the SpotSheet UI."
    )
    warnings: list[str] = Field(
        description="Non-disqualifying cautions (LAANC, stadium events, helipad, data gaps)."
    )
    clearRadiusM: float = Field(
        ge=0.0,
        description=(
            "Radius (m) of largest obstacle-free circle from shapely.maximum_inscribed_circle."
        ),
    )
    maxBldgH100m: float = Field(
        ge=0.0, description="Tallest Overture building within 100 m of launch point (meters)."
    )
    bldgHEstimated: bool = Field(
        description="True if maxBldgH100m was estimated from floor count or footprint area."
    )
    nTrees50m: int = Field(
        ge=0, description="Mapped Overture tree points/wood equivalents within 50 m."
    )
    distPowerLineM: float | None = Field(
        default=None, ge=0.0, description="Meters to nearest power line (null if >500 m)."
    )
    distTowerM: float | None = Field(
        default=None, ge=0.0, description="Meters to nearest power/comm tower (null if >500 m)."
    )
    surface: str = Field(
        description="Surface from Overture land_use.surface, inferred from class, or 'unknown'."
    )
    faaCeilingFt: int | None = Field(
        default=None,
        ge=0,
        description="FAA UAS Facility Map ceiling (ft); null = uncontrolled Class G (400 ft).",
    )
    laancRequired: bool = Field(
        description="True when inside controlled FAA grid requiring LAANC authorization."
    )
    stadiumEventNm: float | None = Field(
        default=None,
        ge=0.0,
        description="Distance (NM) to nearest FAA stadium if <=3.5 NM (3 NM TFR + 0.5 NM VLOS).",
    )
    slopeDeg: float = Field(
        ge=0.0, description="Terrain slope (deg) at launch point from USGS 3DEP 10 m DEM."
    )
    slopeP90Deg: float = Field(
        ge=0.0,
        description="90th-percentile slope (deg) across the clear circle; >10 deg is hard-no.",
    )
    elevM: float = Field(description="Ground elevation (m) at launch point from USGS 3DEP DEM.")
    amenities: Amenities = Field(
        description="Nearest mapped restroom, water, and parking distances."
    )
    nearbyPlaces: list[NearbyPlace] = Field(
        default_factory=list,
        description="Up to 3 nearest open cafes, restaurants, breweries, or hobby shops <=600 m.",
    )
    nwsGrid: NwsGrid = Field(
        description="NWS forecast grid cell used for live browser wind fetches."
    )
    sourceIds: list[str] = Field(
        description="Parent Overture GERS IDs (or FAA site key) for lineage."
    )


class PointGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Point"] = "Point"
    coordinates: list[float] = Field(
        min_length=2, max_length=2, description="Launch point [lon, lat] in WGS84."
    )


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
