import type { Kind, Tier } from "../types/spot";

/** Visual styling for each rating tier; pairs color with a non-color symbol for accessibility. */
export interface TierMeta {
  label: string;
  symbol: string; // Rendered inside MapLibre circles and SpotList/SpotSheet badges
  color: string;
  bg: string;
  border: string;
}

export const TIER_META: Record<Tier, TierMeta> = {
  great: {
    label: "Great",
    symbol: "✓",
    color: "#15803d",
    bg: "#dcfce7",
    border: "#86efac",
  },
  ok: {
    label: "OK",
    symbol: "!",
    color: "#b45309",
    bg: "#fef3c7",
    border: "#fcd34d",
  },
  poor: {
    label: "Poor",
    symbol: "−",
    color: "#b91c1c",
    bg: "#fee2e2",
    border: "#fca5a5",
  },
  nofly: {
    label: "No-fly",
    symbol: "✕",
    color: "#475569",
    bg: "#e2e8f0",
    border: "#cbd5e1",
  },
};

export const CLUB_FIELD_COLOR = "#1d4ed8";

export function spotBadgeSymbol(tier: Tier, kind: Kind): string {
  if (kind === "club_field" && tier !== "nofly") return "★";
  return TIER_META[tier].symbol;
}

export function spotMarkerColor(tier: Tier, kind: Kind): string {
  if (kind === "club_field" && tier !== "nofly") return CLUB_FIELD_COLOR;
  return TIER_META[tier].color;
}
