import { describe, expect, it } from "vitest";
import { evaluateGustMph, evaluateHourFlyability } from "./flyability";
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
});
