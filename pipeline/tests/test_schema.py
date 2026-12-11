"""Starter tests for pipeline configuration and output schema."""

from droneout.config import SCORE_WEIGHTS
from droneout.schema import (
    Amenities,
    NwsGrid,
    PointGeometry,
    Reason,
    SpotFeature,
    SpotFeatureCollection,
    SpotProps,
    Subscores,
)


def test_score_weights_sum_to_100() -> None:
    assert sum(SCORE_WEIGHTS.values()) == 100


def test_spot_feature_collection_roundtrip() -> None:
    fc = SpotFeatureCollection(
        features=[
            SpotFeature(
                geometry=PointGeometry(coordinates=(-105.0844, 40.5853)),
                properties=SpotProps(
                    id="spot-example-1",
                    name="Spring Canyon Park",
                    kind="park",
                    tier="great",
                    score=84,
                    subscores=Subscores(
                        open=0.9,
                        trees=0.8,
                        power=1.0,
                        buildings=0.9,
                        people=0.8,
                        airspace=1.0,
                        slope=0.95,
                        surface=1.0,
                    ),
                    reasons=[Reason(kind="good", text="Open grass 96 m across")],
                    warnings=[],
                    clearRadiusM=48.0,
                    maxBldgH100m=6.0,
                    bldgHEstimated=False,
                    nTrees50m=4,
                    distPowerLineM=180.0,
                    distTowerM=120.0,
                    surface="grass",
                    faaCeilingFt=None,
                    laancRequired=False,
                    stadiumEventNm=None,
                    slopeDeg=1.2,
                    slopeP90Deg=2.1,
                    elevM=1525.0,
                    amenities=Amenities(toilet=110, water=95, parking=80),
                    nwsGrid=NwsGrid(office="BOU", x=63, y=100),
                    sourceIds=["overture-example-id"],
                ),
            )
        ]
    )
    dumped = fc.model_dump_json()
    parsed = SpotFeatureCollection.model_validate_json(dumped)
    assert len(parsed.features) == 1
    assert parsed.features[0].properties.name == "Spring Canyon Park"
