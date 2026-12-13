import type { Kind, Tier } from "../types/spot";
import { COLORS } from "./constants";

/** Visual styling for each rating tier; pairs color with a non-color symbol for accessibility. */
interface TierMeta {
  label: string;
  symbol: string; // Rendered inside MapLibre circles and SpotList/SpotSheet badges
  color: string;
  bg: string;
  border: string;
}

export const TIER_META: Record<Tier, TierMeta> = {
  great: {
    label: "Great",
    symbol: "\u2713",
    color: COLORS.good,
    bg: COLORS.goodBg,
    border: COLORS.goodBorder,
  },
  ok: {
    label: "OK",
    symbol: "!",
    color: COLORS.warn,
    bg: COLORS.warnBg,
    border: COLORS.warnBorder,
  },
  poor: {
    label: "Poor",
    symbol: "-",
    color: COLORS.dangerDark,
    bg: COLORS.dangerBg,
    border: COLORS.dangerBorder,
  },
  nofly: {
    label: "No-fly",
    symbol: "\u2715",
    color: COLORS.inkMuted,
    bg: COLORS.border,
    border: COLORS.borderStrong,
  },
};

export const CLUB_FIELD_COLOR = COLORS.club;
export const CLUB_FIELD_SYMBOL = "\u2605";

export function spotBadgeSymbol(tier: Tier, kind: Kind): string {
  if (kind === "club_field" && tier !== "nofly") return CLUB_FIELD_SYMBOL;
  return TIER_META[tier].symbol;
}

export function spotMarkerColor(tier: Tier, kind: Kind): string {
  if (kind === "club_field" && tier !== "nofly") return CLUB_FIELD_COLOR;
  return TIER_META[tier].color;
}
