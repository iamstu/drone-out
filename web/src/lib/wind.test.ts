import { describe, expect, it } from "vitest";
import {
  cToF,
  degToCompass,
  kmhToMph,
  parseIsoDurationHours,
  parseNwsGridForecast,
  type NwsGridpointResponse,
} from "./wind";

describe("wind parsing utilities", () => {
  it("parses ISO-8601 NWS durations", () => {
    expect(parseIsoDurationHours("PT1H")).toBe(1);
    expect(parseIsoDurationHours("PT11H")).toBe(11);
    expect(parseIsoDurationHours("P1D")).toBe(24);
    expect(parseIsoDurationHours("P1DT6H")).toBe(30);
  });

  it("converts km/h to mph, C to F, and degrees to 8-point compass", () => {
    expect(kmhToMph(16.0934)).toBeCloseTo(10, 1);
    expect(cToF(0)).toBe(32);
    expect(cToF(20)).toBe(68);
    expect(degToCompass(0)).toBe("N");
    expect(degToCompass(90)).toBe("E");
    expect(degToCompass(225)).toBe("SW");
    expect(degToCompass(355)).toBe("N");
  });

  it("expands multi-hour NWS intervals into 6 hourly forecast slots", () => {
    const payload: NwsGridpointResponse = {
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
          values: [
            { validTime: "2026-12-11T13:00:00+00:00/PT6H", value: 315 },
          ],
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

    const nowMs = Date.parse("2026-12-11T13:20:00Z");
    const parsed = parseNwsGridForecast("BOU/63,100", payload, nowMs, 6);
    expect(parsed.hours).toHaveLength(6);
    expect(parsed.hours[0]?.speedMph).toBe(10);
    expect(parsed.hours[0]?.gustMph).toBe(15);
    expect(parsed.hours[0]?.dirCompass).toBe("NW");
    expect(parsed.hours[0]?.tempF).toBe(32);
    expect(parsed.hours[0]?.precipPct).toBe(60);

    // Hour +2 (15:00Z) transitions to 20 mph speed and null gust
    expect(parsed.hours[2]?.speedMph).toBe(20);
    expect(parsed.hours[2]?.gustMph).toBeNull();
  });
});
