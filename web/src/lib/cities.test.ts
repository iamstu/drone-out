import { describe, expect, it } from "vitest";
import { CITIES, DEFAULT_CITY_SLUG, getCityBySlug, isCitySlug } from "./cities";

describe("cities config helpers", () => {
  it("validates supported city slugs and rejects null or unknown values", () => {
    expect(isCitySlug("foco")).toBe(true);
    expect(isCitySlug("sf")).toBe(true);
    expect(isCitySlug("austin")).toBe(true);
    expect(isCitySlug("denver")).toBe(false);
    expect(isCitySlug(null)).toBe(false);
  });

  it("returns matching CityConfig for every configured slug and falls back to default", () => {
    expect(CITIES.map((city) => city.slug)).toEqual(["foco", "sf", "austin"]);
    expect(getCityBySlug(DEFAULT_CITY_SLUG).displayName).toBe(
      "Fort Collins, CO",
    );
    expect(getCityBySlug("sf").displayName).toBe("San Francisco, CA");
    expect(getCityBySlug("austin").displayName).toBe("Austin, TX");
  });
});
