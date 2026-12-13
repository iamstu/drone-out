/** Shared semantic design palette, map layer/source IDs, URLs, and timing constants. */

export const COLORS = {
  // Neutrals
  surface: "#ffffff",
  surfaceSubtle: "#f8fafc",
  surfaceMuted: "#f1f5f9",
  border: "#e2e8f0",
  borderStrong: "#cbd5e1",
  borderHover: "#94a3b8",
  ink: "#0f172a",
  inkStrong: "#1e293b",
  inkSecondary: "#334155",
  inkMuted: "#475569",
  inkSubtle: "#64748b",

  // Suitability / wind status: Good
  good: "#15803d",
  goodDark: "#166534",
  goodDeep: "#14532d",
  goodBg: "#dcfce7",
  goodBgSoft: "#f0fdf4",
  goodBorder: "#86efac",

  // Suitability / wind status: Warning / Marginal
  warn: "#b45309",
  warnMid: "#f59e0b",
  warnDeep: "#78350f",
  warnBg: "#fef3c7",
  warnBgSoft: "#fffbeb",
  warnBorder: "#fcd34d",
  warnBorderSoft: "#fde68a",

  // Suitability / wind status: Danger / No-fly
  danger: "#dc2626",
  dangerDark: "#b91c1c",
  dangerDeep: "#991b1b",
  dangerBg: "#fee2e2",
  dangerBgSoft: "#fef2f2",
  dangerBorder: "#fca5a5",
  dangerBorderSoft: "#fecaca",

  // Accents & map overlays
  accent: "#2563eb",
  accentBg: "#eff6ff",
  club: "#1d4ed8",
  clubDark: "#1e40af",
  stadium: "#9333ea",
  obstaclePower: "#ea580c",
  obstacleTree: "#166534",
  haloWhite: "rgba(255,255,255,0.85)",
} as const;

export const URLS = {
  b4ufly: "https://www.faa.gov/uas/getting_started/b4ufly",
  overtureTilesRoot:
    "https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles",
  nwsApiBase: "https://api.weather.gov",
  googleMapsDirectionsBase: "https://www.google.com/maps/dir/?api=1",
  protomapsGlyphs:
    "https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf",
} as const;

export const ATTRIBUTION =
  "\u00A9 OpenStreetMap contributors (ODbL) | Overture Maps Foundation | FAA | USGS 3DEP | NOAA/NWS";

export const TIME_MS = {
  hour: 3_600_000,
  fetchTimeout: 10_000,
} as const;

export const DEFAULT_TIER_CUTOFFS = {
  great: 75,
  ok: 50,
} as const;

export const MAP_FONTS = {
  regular: ["Noto Sans Regular"] as string[],
  medium: ["Noto Sans Medium"] as string[],
};

export const MAP_SOURCES = {
  overtureBase: "overture_base",
  overtureBuildings: "overture_buildings",
  overtureTransportation: "overture_transportation",
  overlays: "overlays",
  userLocation: "user-location",
  selectedCircle: "selected-circle",
  spots: "spots",
} as const;

export const MAP_LAYERS = {
  spotsCircle: "spots-circle",
  spotsGlyph: "spots-glyph",
  selectedCircleFill: "selected-circle-fill",
  selectedCircleLine: "selected-circle-line",
  overlayProtectedFill: "overlay-protected-fill",
  overlayProtectedOutline: "overlay-protected-outline",
  overlayFaaLine: "overlay-faa-line",
  overlayFaaFillZero: "overlay-faa-fill-zero",
  overlayFaaLabel: "overlay-faa-label",
  overlayStadiumRing: "overlay-stadium-ring",
  obstaclesBuildings: "obstacles-buildings-height",
  obstaclesPowerLine: "obstacles-power-line",
  obstaclesTrees: "obstacles-trees",
  userLocationHalo: "user-location-halo",
  userLocationDot: "user-location-dot",
} as const;
