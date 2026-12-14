// @vitest-environment happy-dom
import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { URLS } from "../lib/constants";
import { useSpots, type DataMeta } from "./useSpots";

const SAMPLE_META: DataMeta = {
  city: "Fort Collins",
  overtureRelease: "2026-11-18.0",
  faaFetchedAtUtc: "2026-12-01T00:00:00Z",
  demSource: "USGS 3DEP",
  demTiles: ["n41w106"],
  generatedAtUtc: "2026-12-01T00:00:00Z",
  gitSha: "abc1234",
  scoreWeights: { open: 30 },
  tierCutoffs: { great: 75, ok: 50 },
  totalSpots: 0,
  countsByTier: { great: 0 },
};

function makeJsonResponse(body: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    json: () => Promise.resolve(body),
    headers: new Headers({ "content-type": "application/json" }),
  } as Response;
}

describe("useSpots", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads datasets and uses local PMTiles when HEAD returns non-HTML 200", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "HEAD") {
        return Promise.resolve({
          ok: true,
          headers: new Headers({ "content-type": "application/octet-stream" }),
        } as Response);
      }
      if (url.endsWith("spots.geojson")) {
        return Promise.resolve(
          makeJsonResponse({ type: "FeatureCollection", features: [] }),
        );
      }
      if (url.endsWith("overlays.geojson")) {
        return Promise.resolve(
          makeJsonResponse({ type: "FeatureCollection", features: [] }),
        );
      }
      return Promise.resolve(makeJsonResponse(SAMPLE_META));
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots());
    expect(result.current.loading).toBe(true);

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBeNull();
    expect(result.current.meta).toEqual(SAMPLE_META);
    expect(result.current.tilesBaseUrl).toContain("/data/tiles");
  });

  it("falls back to Overture S3 tiles when local PMTiles HEAD returns HTML fallback", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "HEAD") {
        return Promise.resolve({
          ok: true,
          headers: new Headers({ "content-type": "text/html; charset=utf-8" }),
        } as Response);
      }
      if (url.endsWith("meta.json")) {
        return Promise.resolve(makeJsonResponse(SAMPLE_META));
      }
      return Promise.resolve(
        makeJsonResponse({ type: "FeatureCollection", features: [] }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots());
    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(result.current.tilesBaseUrl).toBe(
      `${URLS.overtureTilesRoot}/${SAMPLE_META.overtureRelease}`,
    );
  });

  it("falls back to Overture S3 tiles when local PMTiles HEAD throws", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "HEAD") {
        return Promise.reject(new Error("network offline"));
      }
      if (url.endsWith("meta.json")) {
        return Promise.resolve(makeJsonResponse(SAMPLE_META));
      }
      return Promise.resolve(
        makeJsonResponse({ type: "FeatureCollection", features: [] }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots());
    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(result.current.tilesBaseUrl).toBe(
      `${URLS.overtureTilesRoot}/${SAMPLE_META.overtureRelease}`,
    );
  });

  it("surfaces HTTP errors from static dataset fetches", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "HEAD") {
        return Promise.resolve({
          ok: false,
          headers: new Headers(),
        } as Response);
      }
      if (url.endsWith("spots.geojson")) {
        return Promise.resolve(makeJsonResponse({}, false, 404));
      }
      return Promise.resolve(makeJsonResponse(SAMPLE_META));
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots());
    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(result.current.error).toContain("404");
    expect(result.current.spots).toEqual([]);
  });

  it("uses fallback error copy when fetch rejects with a non-Error value", async () => {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === "HEAD") {
        return Promise.resolve({
          ok: false,
          headers: new Headers(),
        } as Response);
      }
      return vi.fn().mockRejectedValue("raw-rejection")() as Promise<Response>;
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots());
    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(result.current.error).toBe("Failed to load map data");
  });

  it("aborts in-flight requests on unmount", () => {
    const signals: AbortSignal[] = [];
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.signal) signals.push(init.signal);
      return new Promise<Response>(() => {});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = renderHook(() => useSpots());
    expect(signals.length).toBeGreaterThan(0);
    expect(signals.every((signal) => !signal.aborted)).toBe(true);

    unmount();
    expect(signals.every((signal) => signal.aborted)).toBe(true);
  });

  it("ignores late resolve and reject settlements after unmount", async () => {
    const lateResolvers: ((response: Response) => void)[] = [];
    const fetchSuccessMock = vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          lateResolvers.push(resolve);
        }),
    );
    vi.stubGlobal("fetch", fetchSuccessMock);

    const firstMount = renderHook(() => useSpots());
    firstMount.unmount();
    for (const resolve of lateResolvers) {
      resolve(makeJsonResponse(SAMPLE_META));
    }
    await Promise.resolve();
    await Promise.resolve();
    expect(firstMount.result.current.loading).toBe(true);

    const lateRejecters: ((reason: Error) => void)[] = [];
    const fetchErrorMock = vi.fn(
      () =>
        new Promise<Response>((_resolve, reject) => {
          lateRejecters.push(reject);
        }),
    );
    vi.stubGlobal("fetch", fetchErrorMock);

    const secondMount = renderHook(() => useSpots());
    secondMount.unmount();
    for (const reject of lateRejecters) {
      reject(new Error("late failure"));
    }
    await Promise.resolve();
    await Promise.resolve();
    expect(secondMount.result.current.error).toBeNull();
  });

  it("loads per-city data path and skips local PMTiles probe for non-default cities", async () => {
    const requestedUrls: string[] = [];
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      requestedUrls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("meta.json")) {
        return Promise.resolve(makeJsonResponse({ ...SAMPLE_META, city: "San Francisco" }));
      }
      return Promise.resolve(
        makeJsonResponse({ type: "FeatureCollection", features: [] }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSpots("sf"));
    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(requestedUrls.some((entry) => entry.startsWith("HEAD "))).toBe(false);
    expect(requestedUrls.some((entry) => entry.includes("data/sf/spots.geojson"))).toBe(true);
    expect(result.current.tilesBaseUrl).toBe(
      `${URLS.overtureTilesRoot}/${SAMPLE_META.overtureRelease}`,
    );
  });
});
