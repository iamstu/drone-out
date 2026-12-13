import type maplibregl from "maplibre-gl";
import { describe, expect, it, vi } from "vitest";
import { MAP_LAYERS, MAP_SOURCES } from "../lib/constants";
import { TIER_META } from "../lib/tiers";
import type { SpotFeature } from "../types/spot";
import {
  buildSpotLayers,
  spotsFeatureCollection,
  syncSelectedSpot,
} from "./spotLayers";

function makeSpot(
  id: string,
  clearRadiusM: number,
  tier: SpotFeature["properties"]["tier"] = "great",
): SpotFeature {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [-105.0844, 40.5853] },
    properties: {
      id,
      name: "City Park",
      kind: "park",
      tier,
      score: tier === "nofly" ? null : 95,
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
      clearRadiusM,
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
    },
  };
}

describe("spotsFeatureCollection", () => {
  it("projects only id, kind, tier and point coordinates", () => {
    const collection = spotsFeatureCollection([makeSpot("city", 50)]);
    expect(collection.features).toEqual([
      {
        type: "Feature",
        geometry: { type: "Point", coordinates: [-105.0844, 40.5853] },
        properties: { id: "city", kind: "park", tier: "great" },
      },
    ]);
  });
});

describe("buildSpotLayers", () => {
  it("returns the four spot and selected-circle layer specs in draw order", () => {
    const layers = buildSpotLayers("city");
    expect(layers.map((layer) => layer.id)).toEqual([
      MAP_LAYERS.selectedCircleFill,
      MAP_LAYERS.selectedCircleLine,
      MAP_LAYERS.spotsCircle,
      MAP_LAYERS.spotsGlyph,
    ]);
  });
});

describe("syncSelectedSpot", () => {
  function createFakeMap(
    hasSpotsLayer: boolean,
    currentZoom: number,
  ): {
    map: maplibregl.Map;
    setData: ReturnType<typeof vi.fn>;
    setPaintProperty: ReturnType<typeof vi.fn>;
    flyTo: ReturnType<typeof vi.fn>;
  } {
    const setData = vi.fn();
    const setPaintProperty = vi.fn();
    const flyTo = vi.fn();
    const map = {
      getLayer: vi.fn((layerId: string) =>
        hasSpotsLayer && layerId === MAP_LAYERS.spotsCircle
          ? { id: layerId }
          : undefined,
      ),
      getSource: vi.fn((sourceId: string) =>
        sourceId === MAP_SOURCES.selectedCircle ? { setData } : undefined,
      ),
      setPaintProperty,
      getZoom: vi.fn(() => currentZoom),
      flyTo,
    } as Partial<maplibregl.Map> as maplibregl.Map;
    return { map, setData, setPaintProperty, flyTo };
  }

  it("clears the selected circle and does not flyTo when spot is null", () => {
    const { map, setData, setPaintProperty, flyTo } = createFakeMap(true, 12);
    syncSelectedSpot(map, null);

    expect(setPaintProperty).toHaveBeenCalledTimes(3);
    expect(setData).toHaveBeenCalledWith({
      type: "FeatureCollection",
      features: [],
    });
    expect(flyTo).not.toHaveBeenCalled();
  });

  it("draws the clear-radius circle, updates highlight paint, and flies to a selected spot", () => {
    const { map, setData, setPaintProperty, flyTo } = createFakeMap(true, 12);
    syncSelectedSpot(map, makeSpot("city", 50, "great"));

    expect(setPaintProperty).toHaveBeenCalledWith(
      MAP_LAYERS.selectedCircleFill,
      "fill-color",
      TIER_META.great.color,
    );
    expect(setPaintProperty).toHaveBeenCalledWith(
      MAP_LAYERS.selectedCircleLine,
      "line-color",
      TIER_META.great.color,
    );
    expect(setData).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "FeatureCollection",
        features: [expect.objectContaining({ type: "Feature" })],
      }),
    );
    expect(flyTo).toHaveBeenCalledWith({
      center: [-105.0844, 40.5853],
      zoom: 14.2,
      duration: 600,
    });
  });

  it("clears the circle when clearRadiusM is 0, preserves higher zoom, and skips missing highlight layer", () => {
    const { map, setData, setPaintProperty, flyTo } = createFakeMap(false, 16);
    syncSelectedSpot(map, makeSpot("prot-1", 0, "nofly"));

    expect(setPaintProperty).not.toHaveBeenCalled();
    expect(setData).toHaveBeenCalledWith({
      type: "FeatureCollection",
      features: [],
    });
    expect(flyTo).toHaveBeenCalledWith({
      center: [-105.0844, 40.5853],
      zoom: 16,
      duration: 600,
    });
  });
});
