// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cToF,
  degToCompass,
  fetchGridForecast,
  getCachedGridForecast,
  gridKey,
  kmhToMph,
  parseIsoDurationHours,
  parseNwsGridForecast,
  type NwsGridpointResponse,
} from "./wind";

const SAMPLE_PAYLOAD: NwsGridpointResponse = {
  properties: {
    windSpeed: {
      uom: "wmoUnit:km_h-1",
      values: [
        { validTime: "2026-12-11T13:00:00+00:00/PT2H", value: 16.0934 }, // 10 mph
        { validTime: "2026-12-11T15:00:00+00:00/PT4H", value: 32.1869 }, // 20 mph
      ],
    },
    windGust: {
      uom: "wmoUnit:km_h-1",
      values: [
        { validTime: "2026-12-11T13:00:00+00:00/PT2H", value: 24.1402 }, // 15 mph
        { validTime: "2026-12-11T15:00:00+00:00/PT4H", value: null },
      ],
    },
    windDirection: {
      uom: "wmoUnit:degree_(angle)",
      values: [{ validTime: "2026-12-11T13:00:00+00:00/PT6H", value: 315 }],
    },
    temperature: {
      uom: "wmoUnit:degC",
      values: [{ validTime: "2026-12-11T13:00:00+00:00/PT6H", value: 0 }],
    },
    probabilityOfPrecipitation: {
      uom: "wmoUnit:percent",
      values: [{ validTime: "2026-12-11T13:00:00+00:00/PT6H", value: 60 }],
    },
  },
};

describe("wind parsing utilities", () => {
  it("formats gridKey and parses ISO-8601 NWS durations including fallbacks", () => {
    expect(gridKey({ office: "BOU", x: 63, y: 100 })).toBe("BOU/63,100");
    expect(parseIsoDurationHours("PT1H")).toBe(1);
    expect(parseIsoDurationHours("PT11H")).toBe(11);
    expect(parseIsoDurationHours("P1D")).toBe(24);
    expect(parseIsoDurationHours("P1DT6H")).toBe(30);
    expect(parseIsoDurationHours("PT30M")).toBe(0.5);
    expect(parseIsoDurationHours("PT0H")).toBe(1);
    expect(parseIsoDurationHours("invalid")).toBe(1);
  });

  it("converts km/h to mph, C to F, and degrees to 8-point compass", () => {
    expect(kmhToMph(16.0934)).toBeCloseTo(10, 1);
    expect(cToF(0)).toBe(32);
    expect(cToF(20)).toBe(68);
    expect(degToCompass(0)).toBe("N");
    expect(degToCompass(90)).toBe("E");
    expect(degToCompass(225)).toBe("SW");
    expect(degToCompass(355)).toBe("N");
    expect(degToCompass(-45)).toBe("NW");
  });

  it("expands multi-hour NWS intervals into 6 hourly forecast slots", () => {
    const nowMs = Date.parse("2026-12-11T13:20:00Z");
    const hours = parseNwsGridForecast(SAMPLE_PAYLOAD, nowMs, 6);
    expect(hours).toHaveLength(6);
    expect(hours[0]?.speedMph).toBe(10);
    expect(hours[0]?.gustMph).toBe(15);
    expect(hours[0]?.dirCompass).toBe("NW");
    expect(hours[0]?.tempF).toBe(32);
    expect(hours[0]?.precipPct).toBe(60);

    // Hour +2 (15:00Z) transitions to 20 mph speed and null gust
    expect(hours[2]?.speedMph).toBe(20);
    expect(hours[2]?.gustMph).toBeNull();
  });

  it("supports knots, m/s, raw mph, Fahrenheit, missing duration, and ignores invalid timestamps", () => {
    const nowMs = Date.parse("2026-12-11T13:00:00Z");
    const knotsAndF: NwsGridpointResponse = {
      properties: {
        windSpeed: {
          uom: "wmoUnit:kt",
          values: [
            { validTime: "2026-12-11T13:00:00+00:00", value: 10 }, // missing /PT1H defaults to 1h
            { validTime: "not-a-date/PT1H", value: 99 },
          ],
        },
        windGust: {
          uom: "wmoUnit:m_s-1",
          values: [{ validTime: "2026-12-11T13:00:00+00:00/PT1H", value: 10 }],
        },
        temperature: {
          uom: "wmoUnit:degF",
          values: [{ validTime: "2026-12-11T13:00:00+00:00/PT1H", value: 72 }],
        },
      },
    };
    const [slotA] = parseNwsGridForecast(knotsAndF, nowMs, 1);
    expect(slotA?.speedMph).toBe(12);
    expect(slotA?.gustMph).toBe(22);
    expect(slotA?.tempF).toBe(72);

    const rawMph: NwsGridpointResponse = {
      properties: {
        windSpeed: {
          uom: "unit:mph",
          values: [{ validTime: "2026-12-11T13:00:00+00:00/PT1H", value: 14 }],
        },
      },
    };
    const [slotB] = parseNwsGridForecast(rawMph, nowMs, 1);
    expect(slotB?.speedMph).toBe(14);
  });
});

describe("NWS wind client caching, deduplication, and concurrency", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
  });

  it("fetches from NWS, writes sessionStorage, deduplicates in-flight calls, and hits cache", async () => {
    const grid = { office: "BOU", x: 1, y: 1 };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(SAMPLE_PAYLOAD),
    });
    vi.stubGlobal("fetch", fetchMock);

    expect(getCachedGridForecast(grid)).toBeNull();

    const [first, second] = await Promise.all([
      fetchGridForecast(grid),
      fetchGridForecast(grid),
    ]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(first).toBe(second);
    expect(getCachedGridForecast(grid)).toEqual(first);

    // Subsequent fetch hits memory cache without calling fetch again
    const third = await fetchGridForecast(grid);
    expect(third).toBe(first);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("reads valid sessionStorage cache and ignores expired or malformed entries", () => {
    const validGrid = { office: "BOU", x: 2, y: 1 };
    const stored = {
      gridKey: "BOU/2,1",
      fetchedAtMs: Date.now(),
      hours: [],
    };
    sessionStorage.setItem("droneout:nws:v2:BOU/2,1", JSON.stringify(stored));
    expect(getCachedGridForecast(validGrid)).toEqual(stored);

    const expiredGrid = { office: "BOU", x: 2, y: 2 };
    sessionStorage.setItem(
      "droneout:nws:v2:BOU/2,2",
      JSON.stringify({ gridKey: "BOU/2,2", fetchedAtMs: 0, hours: [] }),
    );
    expect(getCachedGridForecast(expiredGrid)).toBeNull();

    const badShapeGrid = { office: "BOU", x: 2, y: 3 };
    sessionStorage.setItem("droneout:nws:v2:BOU/2,3", JSON.stringify(null));
    expect(getCachedGridForecast(badShapeGrid)).toBeNull();

    const corruptGrid = { office: "BOU", x: 2, y: 4 };
    sessionStorage.setItem("droneout:nws:v2:BOU/2,4", "{bad-json");
    expect(getCachedGridForecast(corruptGrid)).toBeNull();
  });

  it("handles missing or throwing sessionStorage gracefully", async () => {
    const grid = { office: "BOU", x: 3, y: 1 };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(SAMPLE_PAYLOAD),
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota exceeded");
    });

    await expect(fetchGridForecast(grid)).resolves.toMatchObject({
      gridKey: "BOU/3,1",
    });

    const uncachedGrid = { office: "BOU", x: 3, y: 2 };
    vi.stubGlobal("sessionStorage", undefined);
    expect(getCachedGridForecast(uncachedGrid)).toBeNull();
    await expect(fetchGridForecast(uncachedGrid)).resolves.toMatchObject({
      gridKey: "BOU/3,2",
    });
  });

  it("throws on non-OK HTTP responses and enforces the concurrency limit of 4", async () => {
    const errorGrid = { office: "BOU", x: 4, y: 0 };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 503 }),
    );
    await expect(fetchGridForecast(errorGrid)).rejects.toThrow("503");

    // Trigger 5 concurrent distinct grid fetches to exercise waiting queue (>4)
    const resolvers: (() => void)[] = [];
    let active = 0;
    let peakActive = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        active += 1;
        peakActive = Math.max(peakActive, active);
        return new Promise<Response>((resolve) => {
          resolvers.push(() => {
            active -= 1;
            resolve({
              ok: true,
              json: () => Promise.resolve(SAMPLE_PAYLOAD),
            } as Response);
          });
        });
      }),
    );

    const grids = [1, 2, 3, 4, 5].map((index) => ({
      office: "BOU",
      x: 5,
      y: index,
    }));
    const pending = grids.map((grid) => fetchGridForecast(grid));
    await Promise.resolve();
    expect(peakActive).toBe(4);
    expect(resolvers).toHaveLength(4);

    // Release first 4 so the 5th starts, then release the 5th
    while (resolvers.length > 0) {
      resolvers.shift()?.();
      await Promise.resolve();
      await Promise.resolve();
    }
    const settled = await Promise.all(pending);
    expect(settled).toHaveLength(5);
    expect(peakActive).toBe(4);
  });

  it("aborts the request when the fetch timeout fires", async () => {
    vi.useFakeTimers();
    let capturedSignal: AbortSignal | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) => {
        capturedSignal = init?.signal ?? undefined;
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(new Error("aborted"));
          });
        });
      }),
    );

    const request = fetchGridForecast({ office: "BOU", x: 6, y: 1 });
    vi.advanceTimersByTime(10_000);
    await expect(request).rejects.toThrow("aborted");
    expect(capturedSignal?.aborted).toBe(true);
    vi.useRealTimers();
  });
});
