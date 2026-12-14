import { describe, expect, it } from "vitest";
import { parseHashState, serializeHashState } from "./url";

describe("URL hash state serialization", () => {
  it("parses empty or invalid hash to clean defaults", () => {
    expect(parseHashState("")).toEqual({
      city: "foco",
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "all",
    });
    expect(parseHashState("#city=bogus&class=invalid&filter=bogus&now=0")).toEqual({
      city: "foco",
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "all",
    });
    expect(parseHashState("city=sf&spot=%20%20&filter=nofly")).toEqual({
      city: "sf",
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "nofly",
    });
  });

  it("round-trips non-default state cleanly", () => {
    const state = {
      city: "sf" as const,
      spotId: "sf-abc123",
      droneClass: "standard" as const,
      flyableNow: true,
      filter: "great" as const,
    };
    const hash = serializeHashState(state);
    expect(hash).toBe("#city=sf&spot=sf-abc123&class=standard&now=1&filter=great");
    expect(parseHashState(hash)).toEqual(state);
  });

  it("omits defaults when serializing", () => {
    expect(
      serializeHashState({
        city: "foco",
        spotId: null,
        droneClass: "mini",
        flyableNow: false,
        filter: "all",
      }),
    ).toBe("");
  });
});
