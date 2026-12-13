import type maplibregl from "maplibre-gl";
import type { LayerSpecification } from "maplibre-gl";
import type { FeatureCollection } from "geojson";
import type { LayerVisibility } from "../components/LayerToggle";
import { COLORS, MAP_FONTS, MAP_LAYERS, MAP_SOURCES } from "../lib/constants";

export function emptyFeatureCollection(): FeatureCollection {
  return { type: "FeatureCollection", features: [] };
}

function isGeoJsonSource(source: unknown): source is maplibregl.GeoJSONSource {
  return (
    typeof source === "object" &&
    source !== null &&
    "setData" in source &&
    typeof source.setData === "function"
  );
}

/** Update a MapLibre GeoJSON source's data if the source is loaded. */
export function setGeoJsonData(
  map: maplibregl.Map,
  sourceId: string,
  data: FeatureCollection,
): void {
  const source = map.getSource(sourceId);
  if (isGeoJsonSource(source)) source.setData(data);
}

const OBSTACLES_BUILDINGS_LAYER: LayerSpecification = {
  id: MAP_LAYERS.obstaclesBuildings,
  type: "fill",
  source: MAP_SOURCES.overtureBuildings,
  "source-layer": "building",
  minzoom: 12,
  layout: { visibility: "none" },
  paint: {
    "fill-color": [
      "step",
      ["coalesce", ["get", "height"], 5],
      COLORS.warnMid,
      10,
      COLORS.obstaclePower,
      18,
      COLORS.danger,
    ],
    "fill-opacity": 0.65,
  },
};

const OBSTACLES_POWER_LINE_LAYER: LayerSpecification = {
  id: MAP_LAYERS.obstaclesPowerLine,
  type: "line",
  source: MAP_SOURCES.overtureBase,
  "source-layer": "infrastructure",
  minzoom: 12,
  filter: ["==", ["get", "subtype"], "power"],
  layout: { visibility: "none" },
  paint: { "line-color": COLORS.obstaclePower, "line-width": 2.2 },
};

const OBSTACLES_TREES_LAYER: LayerSpecification = {
  id: MAP_LAYERS.obstaclesTrees,
  type: "circle",
  source: MAP_SOURCES.overtureBase,
  "source-layer": "land",
  minzoom: 12.5,
  filter: ["==", ["get", "subtype"], "tree"],
  layout: { visibility: "none" },
  paint: {
    "circle-radius": ["interpolate", ["linear"], ["zoom"], 12.5, 2, 16, 4.5],
    "circle-color": COLORS.obstacleTree,
    "circle-opacity": 0.7,
  },
};

const OVERLAY_PROTECTED_FILL_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayProtectedFill,
  type: "fill",
  source: MAP_SOURCES.overlays,
  filter: ["==", ["get", "layer"], "protected"],
  paint: { "fill-color": COLORS.borderHover, "fill-opacity": 0.14 },
};

const OVERLAY_PROTECTED_OUTLINE_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayProtectedOutline,
  type: "line",
  source: MAP_SOURCES.overlays,
  filter: ["==", ["get", "layer"], "protected"],
  paint: {
    "line-color": COLORS.inkSubtle,
    "line-width": 1.2,
    "line-dasharray": [3, 2],
  },
};

const OVERLAY_FAA_LINE_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayFaaLine,
  type: "line",
  source: MAP_SOURCES.overlays,
  filter: ["==", ["get", "layer"], "faa_grid"],
  paint: {
    "line-color": [
      "case",
      ["==", ["get", "ceilingFt"], 0],
      COLORS.danger,
      COLORS.accent,
    ],
    "line-opacity": ["case", ["==", ["get", "ceilingFt"], 0], 0.55, 0.28],
    "line-width": 1,
  },
};

const OVERLAY_FAA_FILL_ZERO_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayFaaFillZero,
  type: "fill",
  source: MAP_SOURCES.overlays,
  filter: [
    "all",
    ["==", ["get", "layer"], "faa_grid"],
    ["==", ["get", "ceilingFt"], 0],
  ],
  paint: { "fill-color": COLORS.danger, "fill-opacity": 0.12 },
};

const OVERLAY_FAA_LABEL_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayFaaLabel,
  type: "symbol",
  source: MAP_SOURCES.overlays,
  minzoom: 11.2,
  filter: ["==", ["get", "layer"], "faa_grid"],
  layout: {
    "text-field": ["concat", ["to-string", ["get", "ceilingFt"]], " ft"],
    "text-font": MAP_FONTS.medium,
    "text-size": 10,
  },
  paint: {
    "text-color": [
      "case",
      ["==", ["get", "ceilingFt"], 0],
      COLORS.dangerDark,
      COLORS.club,
    ],
    "text-halo-color": COLORS.haloWhite,
    "text-halo-width": 1.5,
  },
};

const OVERLAY_STADIUM_RING_LAYER: LayerSpecification = {
  id: MAP_LAYERS.overlayStadiumRing,
  type: "line",
  source: MAP_SOURCES.overlays,
  filter: ["==", ["get", "layer"], "stadium_ring"],
  paint: {
    "line-color": COLORS.stadium,
    "line-opacity": 0.45,
    "line-width": 1.6,
    "line-dasharray": [6, 4],
  },
};

const USER_LOCATION_HALO_LAYER: LayerSpecification = {
  id: MAP_LAYERS.userLocationHalo,
  type: "circle",
  source: MAP_SOURCES.userLocation,
  paint: {
    "circle-radius": 14,
    "circle-color": COLORS.accent,
    "circle-opacity": 0.2,
  },
};

const USER_LOCATION_DOT_LAYER: LayerSpecification = {
  id: MAP_LAYERS.userLocationDot,
  type: "circle",
  source: MAP_SOURCES.userLocation,
  paint: {
    "circle-radius": 6,
    "circle-color": COLORS.accent,
    "circle-stroke-color": COLORS.surface,
    "circle-stroke-width": 2.5,
  },
};

/** Toggleable Overture PMTiles obstacle layers (building heights, power lines, trees). */
export const OBSTACLE_LAYERS: readonly LayerSpecification[] = [
  OBSTACLES_BUILDINGS_LAYER,
  OBSTACLES_POWER_LINE_LAYER,
  OBSTACLES_TREES_LAYER,
];

/** Static GeoJSON boundary overlays (Natural Areas, FAA LAANC grids, stadium 3 NM ring). */
export const OVERLAY_LAYERS: readonly LayerSpecification[] = [
  OVERLAY_PROTECTED_FILL_LAYER,
  OVERLAY_PROTECTED_OUTLINE_LAYER,
  OVERLAY_FAA_LINE_LAYER,
  OVERLAY_FAA_FILL_ZERO_LAYER,
  OVERLAY_FAA_LABEL_LAYER,
  OVERLAY_STADIUM_RING_LAYER,
];

/** Blue GPS position halo & dot for the user's current location. */
export const USER_LOCATION_LAYERS: readonly LayerSpecification[] = [
  USER_LOCATION_HALO_LAYER,
  USER_LOCATION_DOT_LAYER,
];

const LAYER_GROUP_ENTRIES: readonly (readonly [
  keyof LayerVisibility,
  readonly string[],
])[] = [
  [
    "naturalAreas",
    [MAP_LAYERS.overlayProtectedFill, MAP_LAYERS.overlayProtectedOutline],
  ],
  [
    "faaGrid",
    [
      MAP_LAYERS.overlayFaaLine,
      MAP_LAYERS.overlayFaaFillZero,
      MAP_LAYERS.overlayFaaLabel,
    ],
  ],
  ["stadiumRing", [MAP_LAYERS.overlayStadiumRing]],
  [
    "obstacles",
    [
      MAP_LAYERS.obstaclesBuildings,
      MAP_LAYERS.obstaclesPowerLine,
      MAP_LAYERS.obstaclesTrees,
    ],
  ],
];

/** Sync MapLibre layer visibility from LayerToggle state. */
export function applyLayerVisibility(
  map: maplibregl.Map,
  layers: LayerVisibility,
): void {
  for (const [group, layerIds] of LAYER_GROUP_ENTRIES) {
    const visibility = layers[group] ? "visible" : "none";
    for (const layerId of layerIds) {
      if (map.getLayer(layerId)) {
        map.setLayoutProperty(layerId, "visibility", visibility);
      }
    }
  }
}
