import { describe, expect, it } from "vitest";
import { formatClearDiameter, formatFaaCeiling } from "./format";

describe("formatFaaCeiling", () => {
  it("formats null and undefined as uncontrolled 400 ft", () => {
    expect(formatFaaCeiling(null)).toBe("400 ft (uncontrolled)");
    expect(formatFaaCeiling(undefined)).toBe("400 ft (uncontrolled)");
  });

  it("formats 0 ft as no-fly and positive ceilings with LAANC", () => {
    expect(formatFaaCeiling(0)).toBe("0 ft (no-fly)");
    expect(formatFaaCeiling(200)).toBe("200 ft | LAANC");
    expect(formatFaaCeiling(400)).toBe("400 ft | LAANC");
  });
});

describe("formatClearDiameter", () => {
  it("returns N/A for non-positive clear radii", () => {
    expect(formatClearDiameter(0)).toBe("N/A");
    expect(formatClearDiameter(-5)).toBe("N/A");
  });

  it("doubles and rounds positive clear radii into a diameter label", () => {
    expect(formatClearDiameter(25.4)).toBe("~51 m clear");
    expect(formatClearDiameter(60)).toBe("~120 m clear");
  });
});
