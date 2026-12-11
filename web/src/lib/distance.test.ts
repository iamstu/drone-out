import { describe, expect, it } from "vitest";
import {
  createCirclePolygon,
  distanceMeters,
  formatDistanceM,
} from "./distance";

describe("distance utilities", () => {
  it("computes accurate Haversine distance in meters", () => {
    // ~1 degree of latitude is ~111.19 km
    const d = distanceMeters(-105.08, 40.0, -105.08, 41.0);
    expect(d).toBeGreaterThan(110_500);
    expect(d).toBeLessThan(111_500);
    expect(distanceMeters(-105.08, 40.58, -105.08, 40.58)).toBe(0);
  });

  it("formats meters and kilometers cleanly", () => {
    expect(formatDistanceM(84.6)).toBe("85 m");
    expect(formatDistanceM(999)).toBe("999 m");
    expect(formatDistanceM(1460)).toBe("1.5 km");
  });

  it("creates a closed circle polygon with expected radius", () => {
    const circle = createCirclePolygon(-105.08, 40.58, 100, 32);
    const ring = circle.geometry.coordinates[0]!;
    expect(ring.length).toBe(33);
    expect(ring[0]).toEqual(ring[ring.length - 1]);
    const first = ring[0]!;
    const d = distanceMeters(-105.08, 40.58, first[0]!, first[1]!);
    expect(d).toBeCloseTo(100, 0);
  });
});
