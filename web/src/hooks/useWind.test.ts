// @vitest-environment happy-dom
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as windModule from "../lib/wind";
import type { GridForecast } from "../lib/wind";
import type { NwsGrid, SpotFeature } from "../types/spot";

const mockGetCachedGridForecast = vi.fn<
  (grid: NwsGrid) => GridForecast | null
>();
const mockFetchGridForecast = vi.fn<(grid: NwsGrid) => Promise<GridForecast>>();

vi.mock("../lib/wind", async (importOriginal) => {
  const actual = await importOriginal<typeof windModule>();
  return {
    ...actual,
    getCachedGridForecast: (grid: NwsGrid): GridForecast | null =>
      mockGetCachedGridForecast(grid),
    fetchGridForecast: (grid: NwsGrid): Promise<GridForecast> =>
      mockFetchGridForecast(grid),
  };
});

import { useWind } from "./useWind";

const GRID_A: NwsGrid = { office: "BOU", x: 62, y: 100 };
const GRID_B: NwsGrid = { office: "BOU", x: 63, y: 101 };

function makeForecast(key: string): GridForecast {
  return {
    gridKey: key,
    fetchedAtMs: 1_700_000_000_000,
    hours: [
      {
        timeMs: 1_700_000_000_000,
        speedMph: 6,
        gustMph: 10,
        dirDeg: 180,
        dirCompass: "S",
        tempF: 68,
        precipPct: 0,
      },
    ],
  };
}

function makeSpot(
  id: string,
  tier: SpotFeature["properties"]["tier"],
  nwsGrid: NwsGrid,
): SpotFeature {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [-105.08, 40.58] },
    properties: {
      id,
      name: id,
      kind: "park",
      tier,
      score: tier === "nofly" ? null : 80,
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
      clearRadiusM: 40,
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
      nwsGrid,
      sourceIds: [],
    },
  };
}

describe("useWind", () => {
  beforeEach(() => {
    mockGetCachedGridForecast.mockReset();
    mockFetchGridForecast.mockReset();
  });

  it("populates ready state immediately from cache without fetching", () => {
    const cached = makeForecast("BOU/62,100");
    mockGetCachedGridForecast.mockReturnValue(cached);

    const { result } = renderHook(() => useWind());
    act(() => {
      result.current.loadForGrid(GRID_A);
    });

    expect(mockFetchGridForecast).not.toHaveBeenCalled();
    expect(result.current.entries["BOU/62,100"]).toEqual({
      status: "ready",
      forecast: cached,
    });
    expect(result.current.forecasts["BOU/62,100"]).toEqual(cached);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.apiUnavailable).toBe(false);

    // Calling again when already ready keeps state stable
    const previousEntries = result.current.entries;
    act(() => {
      result.current.loadForGrid(GRID_A);
    });
    expect(result.current.entries).toBe(previousEntries);
  });

  it("transitions loading -> ready when network fetch resolves", async () => {
    mockGetCachedGridForecast.mockReturnValue(null);
    let resolveFetch: (forecast: GridForecast) => void = () => {};
    mockFetchGridForecast.mockReturnValue(
      new Promise<GridForecast>((resolve) => {
        resolveFetch = resolve;
      }),
    );

    const { result } = renderHook(() => useWind());
    act(() => {
      result.current.loadForGrid(GRID_A);
    });

    expect(result.current.isLoading).toBe(true);
    expect(result.current.entries["BOU/62,100"]).toEqual({ status: "loading" });

    // Re-invoking while loading does not create a new state object
    const loadingEntries = result.current.entries;
    act(() => {
      result.current.loadForGrid(GRID_A);
    });
    expect(result.current.entries).toBe(loadingEntries);

    const forecast = makeForecast("BOU/62,100");
    act(() => {
      resolveFetch(forecast);
    });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.forecasts["BOU/62,100"]).toEqual(forecast);
    expect(result.current.apiUnavailable).toBe(false);
  });

  it("marks apiUnavailable only when every attempted grid fails", async () => {
    mockGetCachedGridForecast.mockReturnValue(null);
    mockFetchGridForecast
      .mockRejectedValueOnce(new Error("NWS 503"))
      .mockResolvedValueOnce(makeForecast("BOU/63,101"));

    const { result } = renderHook(() => useWind());
    act(() => {
      result.current.loadForGrid(GRID_A);
    });

    await waitFor(() =>
      expect(result.current.entries["BOU/62,100"]?.status).toBe("error"),
    );
    expect(result.current.entries["BOU/62,100"]).toEqual({
      status: "error",
      message: "NWS 503",
    });
    expect(result.current.apiUnavailable).toBe(true);

    act(() => {
      result.current.loadForGrid(GRID_B);
    });
    await waitFor(() =>
      expect(result.current.entries["BOU/63,101"]?.status).toBe("ready"),
    );
    expect(result.current.apiUnavailable).toBe(false);
  });

  it("uses fallback error copy when fetch rejects with a non-Error value", async () => {
    mockGetCachedGridForecast.mockReturnValue(null);
    mockFetchGridForecast.mockRejectedValueOnce("offline");

    const { result } = renderHook(() => useWind());
    act(() => {
      result.current.loadForGrid(GRID_A);
    });

    await waitFor(() =>
      expect(result.current.entries["BOU/62,100"]).toEqual({
        status: "error",
        message: "NWS wind request failed",
      }),
    );
  });

  it("loadForSpots skips nofly spots and deduplicates shared NWS grid cells", async () => {
    mockGetCachedGridForecast.mockReturnValue(null);
    mockFetchGridForecast.mockImplementation((grid) =>
      Promise.resolve(makeForecast(`${grid.office}/${grid.x},${grid.y}`)),
    );

    const spots = [
      makeSpot("a", "great", GRID_A),
      makeSpot("b", "ok", GRID_A), // duplicate grid
      makeSpot("c", "nofly", GRID_B), // skipped because nofly
    ];

    const { result } = renderHook(() => useWind());
    act(() => {
      result.current.loadForSpots(spots);
    });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(mockFetchGridForecast).toHaveBeenCalledTimes(1);
    expect(mockFetchGridForecast).toHaveBeenCalledWith(GRID_A);
  });
});
