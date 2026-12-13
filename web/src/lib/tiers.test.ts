import { describe, expect, it } from "vitest";
import {
  CLUB_FIELD_COLOR,
  CLUB_FIELD_SYMBOL,
  TIER_META,
  spotBadgeSymbol,
  spotMarkerColor,
} from "./tiers";

describe("spotBadgeSymbol", () => {
  it("returns tier symbols for park spots across all tiers", () => {
    expect(spotBadgeSymbol("great", "park")).toBe(TIER_META.great.symbol);
    expect(spotBadgeSymbol("ok", "park")).toBe(TIER_META.ok.symbol);
    expect(spotBadgeSymbol("poor", "park")).toBe(TIER_META.poor.symbol);
    expect(spotBadgeSymbol("nofly", "park")).toBe(TIER_META.nofly.symbol);
  });

  it("uses the club star for flyable club fields and nofly symbol when disqualified", () => {
    expect(spotBadgeSymbol("great", "club_field")).toBe(CLUB_FIELD_SYMBOL);
    expect(spotBadgeSymbol("ok", "club_field")).toBe(CLUB_FIELD_SYMBOL);
    expect(spotBadgeSymbol("poor", "club_field")).toBe(CLUB_FIELD_SYMBOL);
    expect(spotBadgeSymbol("nofly", "club_field")).toBe(TIER_META.nofly.symbol);
  });
});

describe("spotMarkerColor", () => {
  it("returns tier colors for park spots", () => {
    expect(spotMarkerColor("great", "park")).toBe(TIER_META.great.color);
    expect(spotMarkerColor("ok", "park")).toBe(TIER_META.ok.color);
    expect(spotMarkerColor("poor", "park")).toBe(TIER_META.poor.color);
    expect(spotMarkerColor("nofly", "park")).toBe(TIER_META.nofly.color);
  });

  it("uses the club blue color for flyable club fields and nofly grey when disqualified", () => {
    expect(spotMarkerColor("great", "club_field")).toBe(CLUB_FIELD_COLOR);
    expect(spotMarkerColor("nofly", "club_field")).toBe(TIER_META.nofly.color);
  });
});
