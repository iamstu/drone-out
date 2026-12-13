import { describe, expect, it } from "vitest";
import {
  evaluateGustMph,
  evaluateHourFlyability,
  findBestFlightWindow,
} from "./flyability";
import type { HourlyWind } from "./wind";

describe("evaluateGustMph", () => {
  it("classifies Mini drone gust limits", () => {
    expect(evaluateGustMph(14.9, "mini")).toBe("good");
    expect(evaluateGustMph(15, "mini")).toBe("marginal");
    expect(evaluateGustMph(20, "mini")).toBe("marginal");
    expect(evaluateGustMph(20.1, "mini")).toBe("nofly");
  });

  it("classifies Standard drone gust limits", () => {
    expect(evaluateGustMph(17.9, "standard")).toBe("good");
    expect(evaluateGustMph(18, "standard")).toBe("marginal");
    expect(evaluateGustMph(24, "standard")).toBe("marginal");
    expect(evaluateGustMph(24.1, "standard")).toBe("nofly");
  });
});

describe("evaluateHourFlyability", () => {
  it("emits freezing and precipitation alerts and falls back to sustained wind when gust is null", () => {
    const hour: HourlyWind = {
      timeMs: Date.parse("2026-12-11T15:00:00Z"),
      speedMph: 22,
      gustMph: null,
      dirDeg: 315,
      dirCompass: "NW",
      tempF: 28,
      precipPct: 55,
    };
    const mini = evaluateHourFlyability(hour, "mini");
    expect(mini.status).toBe("nofly");
    expect(mini.effectiveMph).toBe(22);
    expect(mini.alerts).toHaveLength(2);

    const standard = evaluateHourFlyability(hour, "standard");
    expect(standard.status).toBe("marginal");
  });

  it("falls back to marginal with no alerts when wind data is missing and weather is mild", () => {
    const hour: HourlyWind = {
      timeMs: Date.parse("2026-12-11T15:00:00Z"),
      speedMph: null,
      gustMph: null,
      dirDeg: null,
      dirCompass: null,
      tempF: 68,
      precipPct: 10,
    };
    const result = evaluateHourFlyability(hour, "mini");
    expect(result).toEqual({
      status: "marginal",
      effectiveMph: null,
      alerts: [],
    });
  });
});

describe("findBestFlightWindow", () => {
  const baseMs = Date.parse("2026-12-11T15:00:00Z"); // 8 AM MST
  const mkHour = (
    offsetH: number,
    gustMph: number,
    precipPct: number | null = 0,
  ): HourlyWind => ({
    timeMs: baseMs + offsetH * 3_600_000,
    speedMph: Math.max(0, gustMph - 3),
    gustMph,
    dirDeg: 270,
    dirCompass: "W",
    tempF: 45,
    precipPct,
  });

  it("picks the calmest 2-hour daylight window and skips windy/rainy hours", () => {
    const hours = [
      mkHour(0, 24), // 9 AM: too windy
      mkHour(1, 16), // 10 AM: marginal
      mkHour(2, 8), // 11 AM: good
      mkHour(3, 6), // 12 PM: good -> best 2h window (11 AM - 1 PM)
      mkHour(4, 5, 70), // 1 PM: rainy
      mkHour(5, 4), // 2 PM: good
    ];
    const win = findBestFlightWindow(
      hours,
      "mini",
      (ms) => 9 + Math.round((ms - baseMs) / 3_600_000),
    );
    expect(win).not.toBeNull();
    expect(win?.startMs).toBe(hours[2]!.timeMs);
    expect(win?.endMs).toBe(hours[3]!.timeMs + 3_600_000);
    expect(win?.maxGustMph).toBe(8);
    expect(win?.status).toBe("good");
    expect(win?.isNow).toBe(false);
  });

  it("returns null when input is empty or all daylight hours are too windy", () => {
    expect(findBestFlightWindow([], "mini")).toBeNull();
    const hours = [mkHour(0, 25), mkHour(1, 28), mkHour(2, 22)];
    const win = findBestFlightWindow(hours, "mini", () => 12);
    expect(win).toBeNull();
  });

  it("falls back to a single flyable daylight hour, handles marginal windows, and skips night", () => {
    const hours = [
      mkHour(0, 17, null), // 10 AM: marginal (precip null allowed)
      mkHour(1, 26), // 11 AM: too windy (breaks 2h window)
      mkHour(2, 4), // 11 PM: nighttime -> excluded
    ];
    const localHours = [10, 11, 23];
    const win = findBestFlightWindow(hours, "mini", (ms) => {
      const idx = Math.round((ms - baseMs) / 3_600_000);
      return localHours[idx] ?? 12;
    });
    expect(win).toEqual({
      startMs: hours[0]!.timeMs,
      endMs: hours[0]!.timeMs + 3_600_000,
      maxGustMph: 17,
      status: "marginal",
      isNow: true,
    });
  });

  it("uses the default local-hour getter when none is supplied", () => {
    const noonLocal = new Date(2026, 5, 15, 12, 0, 0).getTime();
    const hours: HourlyWind[] = [
      {
        timeMs: noonLocal,
        speedMph: 5,
        gustMph: 8,
        dirDeg: 90,
        dirCompass: "E",
        tempF: 70,
        precipPct: 0,
      },
    ];
    const win = findBestFlightWindow(hours, "mini");
    expect(win?.startMs).toBe(noonLocal);
    expect(win?.status).toBe("good");
  });
});
