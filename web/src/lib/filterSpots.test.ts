import { describe, expect, it } from "vitest";
import type { SpotFeature } from "../types/spot";
import { countSpotsByFilter, filterAndSortSpots } from "./filterSpots";
import type { GridForecast } from "./wind";

function makeSpot(
  overrides: Partial<SpotFeature["properties"]> & { id: string; name: string },
): SpotFeature {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [-105.08, 40.58] },
    properties: {
      kind: "park",
      tier: "great",
      score: 85,
      subscores: {
        open: 1,
        trees: 1,
        power: 1,
        buildings: 1,
        people: 1,
        airspace: 1,
        slope: 1,
        surface: 1,
      },
      reasons: [],
      warnings: [],
      clearRadiusM: 45,
      maxBldgH100m: 5,
      bldgHEstimated: false,
      nTrees50m: 0,
      distPowerLineM: null,
      distTowerM: null,
      surface: "grass",
      faaCeilingFt: null,
      laancRequired: false,
      stadiumEventNm: null,
      slopeDeg: 1,
      slopeP90Deg: 1,
      elevM: 1520,
      amenities: { toilet: null, water: null, parking: null },
      nearbyPlaces: [],
      nwsGrid: { office: "BOU", x: 62, y: 100 },
      sourceIds: [],
      ...overrides,
    },
  };
}

function makeForecast(gridKey: string, gustMph: number): GridForecast {
  return {
    gridKey,
    fetchedAtMs: 1_700_000_000_000,
    hours: [
      {
        timeMs: 1_700_000_000_000,
        speedMph: Math.max(0, gustMph - 4),
        gustMph,
        dirDeg: 90,
        dirCompass: "E",
        tempF: 65,
        precipPct: 0,
      },
    ],
  };
}

const SPOTS: SpotFeature[] = [
  makeSpot({ id: "city", name: "City Park", tier: "great", score: 95 }),
  makeSpot({
    id: "lee",
    name: "Lee Martinez Park",
    tier: "ok",
    score: 62,
    nwsGrid: { office: "BOU", x: 63, y: 101 },
  }),
  makeSpot({
    id: "club",
    name: "FoCo RC Club",
    kind: "club_field",
    tier: "great",
    score: 90,
    nwsGrid: { office: "BOU", x: 64, y: 102 },
  }),
  makeSpot({
    id: "natural",
    name: "Cathy Fromme Natural Area",
    tier: "nofly",
    score: null,
  }),
];

describe("countSpotsByFilter", () => {
  it("counts spots accurately for every filter pill", () => {
    expect(countSpotsByFilter(SPOTS)).toEqual({
      all: 4,
      great: 2,
      ok: 1,
      club: 1,
      nofly: 1,
    });
  });
});

describe("filterAndSortSpots", () => {
  const baseOptions = {
    filter: "all" as const,
    query: "",
    flyableNow: false,
    forecasts: {},
    droneClass: "mini" as const,
    sortMode: "score" as const,
    distancesById: {},
    hasLocation: false,
  };

  it("filters by each tier pill and case-insensitive search query", () => {
    expect(
      filterAndSortSpots(SPOTS, { ...baseOptions, filter: "great" }).map(
        (spot) => spot.properties.id,
      ),
    ).toEqual(["city", "club"]);
    expect(
      filterAndSortSpots(SPOTS, { ...baseOptions, filter: "ok" }).map(
        (spot) => spot.properties.id,
      ),
    ).toEqual(["lee"]);
    expect(
      filterAndSortSpots(SPOTS, { ...baseOptions, filter: "club" }).map(
        (spot) => spot.properties.id,
      ),
    ).toEqual(["club"]);
    expect(
      filterAndSortSpots(SPOTS, { ...baseOptions, filter: "nofly" }).map(
        (spot) => spot.properties.id,
      ),
    ).toEqual(["natural"]);
    expect(
      filterAndSortSpots(SPOTS, { ...baseOptions, query: "  martinez " }).map(
        (spot) => spot.properties.id,
      ),
    ).toEqual(["lee"]);
  });

  it("excludes nofly spots and too-windy spots when flyableNow is enabled", () => {
    const forecasts: Record<string, GridForecast> = {
      "BOU/62,100": makeForecast("BOU/62,100", 12), // calm for mini
      "BOU/63,101": makeForecast("BOU/63,101", 25), // nofly for mini (>20 mph)
      // BOU/64,102 intentionally missing -> kept until forecast loads
    };

    const result = filterAndSortSpots(SPOTS, {
      ...baseOptions,
      flyableNow: true,
      forecasts,
      droneClass: "mini",
    });

    expect(result.map((spot) => spot.properties.id)).toEqual(["city", "club"]);
  });

  it("sorts by nearest distance only when sortMode is distance and location exists", () => {
    const distancesById = { lee: 200, city: 900 };

    // Without location, preserves input order
    const withoutLocation = filterAndSortSpots(SPOTS, {
      ...baseOptions,
      sortMode: "distance",
      distancesById,
      hasLocation: false,
    });
    expect(withoutLocation.map((spot) => spot.properties.id)).toEqual([
      "city",
      "lee",
      "club",
      "natural",
    ]);

    // With location, nearest first and missing distances last
    const withLocation = filterAndSortSpots(SPOTS, {
      ...baseOptions,
      sortMode: "distance",
      distancesById,
      hasLocation: true,
    });
    expect(withLocation.map((spot) => spot.properties.id)).toEqual([
      "lee",
      "city",
      "club",
      "natural",
    ]);
  });
});
