import { describe, expect, it } from "vitest";
import { parseHashState, serializeHashState } from "./url";

describe("URL hash state serialization", () => {
  it("parses empty or invalid hash to clean defaults", () => {
    expect(parseHashState("")).toEqual({
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "all",
    });
    expect(parseHashState("#class=invalid&filter=bogus&now=0")).toEqual({
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "all",
    });
    expect(parseHashState("spot=%20%20&filter=nofly")).toEqual({
      spotId: null,
      droneClass: "mini",
      flyableNow: false,
      filter: "nofly",
    });
  });

  it("round-trips non-default state cleanly", () => {
    const state = {
      spotId: "foco-abc123",
      droneClass: "standard" as const,
      flyableNow: true,
      filter: "great" as const,
    };
    const hash = serializeHashState(state);
    expect(hash).toBe("#spot=foco-abc123&class=standard&now=1&filter=great");
    expect(parseHashState(hash)).toEqual(state);
  });

  it("omits defaults when serializing", () => {
    expect(
      serializeHashState({
        spotId: null,
        droneClass: "mini",
        flyableNow: false,
        filter: "all",
      }),
    ).toBe("");
  });
});
