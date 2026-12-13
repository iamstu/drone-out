import { describe, expect, it } from "vitest";
import { ATTRIBUTION, MAP_SOURCES } from "../lib/constants";
import { buildOvertureBasemapStyle } from "./basemapStyle";

describe("buildOvertureBasemapStyle", () => {
  it("wires all three Overture PMTiles sources to the given base URL with attribution", () => {
    const style = buildOvertureBasemapStyle("https://example.com/tiles");

    expect(style.version).toBe(8);
    expect(style.sources[MAP_SOURCES.overtureBase]).toMatchObject({
      type: "vector",
      url: "pmtiles://https://example.com/tiles/base.pmtiles",
      attribution: ATTRIBUTION,
    });
    expect(style.sources[MAP_SOURCES.overtureBuildings]).toMatchObject({
      type: "vector",
      url: "pmtiles://https://example.com/tiles/buildings.pmtiles",
    });
    expect(style.sources[MAP_SOURCES.overtureTransportation]).toMatchObject({
      type: "vector",
      url: "pmtiles://https://example.com/tiles/transportation.pmtiles",
    });
    expect(style.layers.length).toBeGreaterThan(0);
  });
});
