import type maplibregl from "maplibre-gl";
import { describe, expect, it, vi } from "vitest";
import { MAP_LAYERS } from "../lib/constants";
import {
  applyLayerVisibility,
  emptyFeatureCollection,
  setGeoJsonData,
} from "./overlayLayers";

describe("emptyFeatureCollection", () => {
  it("returns an empty GeoJSON FeatureCollection", () => {
    expect(emptyFeatureCollection()).toEqual({
      type: "FeatureCollection",
      features: [],
    });
  });
});

describe("setGeoJsonData", () => {
  it("calls setData when the map source is a GeoJSONSource", () => {
    const setData = vi.fn();
    const fakeMap = {
      getSource: vi.fn().mockReturnValue({ setData }),
    } as Partial<maplibregl.Map> as maplibregl.Map;

    const data = emptyFeatureCollection();
    setGeoJsonData(fakeMap, "spots", data);
    expect(setData).toHaveBeenCalledWith(data);
  });

  it("ignores missing or non-GeoJSON sources safely", () => {
    const missingMap = {
      getSource: vi.fn().mockReturnValue(undefined),
    } as Partial<maplibregl.Map> as maplibregl.Map;
    const vectorMap = {
      getSource: vi.fn().mockReturnValue({ type: "vector" }),
    } as Partial<maplibregl.Map> as maplibregl.Map;

    expect(() =>
      setGeoJsonData(missingMap, "spots", emptyFeatureCollection()),
    ).not.toThrow();
    expect(() =>
      setGeoJsonData(vectorMap, "overture_base", emptyFeatureCollection()),
    ).not.toThrow();
  });
});

describe("applyLayerVisibility", () => {
  it("updates visibility for existing layers and skips layers not on the map", () => {
    const presentLayers = new Set<string>([
      MAP_LAYERS.overlayProtectedFill,
      MAP_LAYERS.overlayFaaLine,
      MAP_LAYERS.overlayStadiumRing,
      MAP_LAYERS.obstaclesBuildings,
    ]);
    const setLayoutProperty = vi.fn();
    const fakeMap = {
      getLayer: vi.fn((layerId: string) =>
        presentLayers.has(layerId) ? { id: layerId } : undefined,
      ),
      setLayoutProperty,
    } as Partial<maplibregl.Map> as maplibregl.Map;

    applyLayerVisibility(fakeMap, {
      faaGrid: true,
      naturalAreas: false,
      stadiumRing: true,
      obstacles: false,
    });

    expect(setLayoutProperty).toHaveBeenCalledTimes(4);
    expect(setLayoutProperty).toHaveBeenCalledWith(
      MAP_LAYERS.overlayProtectedFill,
      "visibility",
      "none",
    );
    expect(setLayoutProperty).toHaveBeenCalledWith(
      MAP_LAYERS.overlayFaaLine,
      "visibility",
      "visible",
    );
    expect(setLayoutProperty).toHaveBeenCalledWith(
      MAP_LAYERS.overlayStadiumRing,
      "visibility",
      "visible",
    );
    expect(setLayoutProperty).toHaveBeenCalledWith(
      MAP_LAYERS.obstaclesBuildings,
      "visibility",
      "none",
    );
  });
});
