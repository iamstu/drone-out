import type maplibregl from "maplibre-gl";
import type { ExpressionSpecification, LayerSpecification } from "maplibre-gl";
import type { FeatureCollection, Point } from "geojson";
import { COLORS, MAP_FONTS, MAP_LAYERS, MAP_SOURCES } from "../lib/constants";
import { createCirclePolygon } from "../lib/distance";
import {
  CLUB_FIELD_COLOR,
  CLUB_FIELD_SYMBOL,
  TIER_META,
  spotMarkerColor,
} from "../lib/tiers";
import type { SpotFeature } from "../types/spot";
import { emptyFeatureCollection, setGeoJsonData } from "./overlayLayers";

const CLUB_FIELD_ACTIVE: ExpressionSpecification = [
  "all",
  ["==", ["get", "kind"], "club_field"],
  ["!=", ["get", "tier"], "nofly"],
];

const SPOT_CIRCLE_COLOR: ExpressionSpecification = [
  "case",
  CLUB_FIELD_ACTIVE,
  CLUB_FIELD_COLOR,
  [
    "match",
    ["get", "tier"],
    "great",
    TIER_META.great.color,
    "ok",
    TIER_META.ok.color,
    "poor",
    TIER_META.poor.color,
    TIER_META.nofly.color,
  ],
];

const SPOT_GLYPH_FIELD: ExpressionSpecification = [
  "case",
  CLUB_FIELD_ACTIVE,
  CLUB_FIELD_SYMBOL,
  [
    "match",
    ["get", "tier"],
    "great",
    TIER_META.great.symbol,
    "ok",
    TIER_META.ok.symbol,
    "poor",
    TIER_META.poor.symbol,
    TIER_META.nofly.symbol,
  ],
];

const SELECTED_CIRCLE_FILL_LAYER: LayerSpecification = {
  id: MAP_LAYERS.selectedCircleFill,
  type: "fill",
  source: MAP_SOURCES.selectedCircle,
  paint: { "fill-color": TIER_META.great.color, "fill-opacity": 0.18 },
};

const SELECTED_CIRCLE_LINE_LAYER: LayerSpecification = {
  id: MAP_LAYERS.selectedCircleLine,
  type: "line",
  source: MAP_SOURCES.selectedCircle,
  paint: {
    "line-color": TIER_META.great.color,
    "line-width": 2.5,
    "line-dasharray": [4, 2],
  },
};

const SPOTS_GLYPH_LAYER: LayerSpecification = {
  id: MAP_LAYERS.spotsGlyph,
  type: "symbol",
  source: MAP_SOURCES.spots,
  layout: {
    "text-field": SPOT_GLYPH_FIELD,
    "text-font": MAP_FONTS.medium,
    "text-size": 10,
    "text-allow-overlap": true,
    "text-ignore-placement": true,
  },
  paint: { "text-color": COLORS.surface },
};

function spotRadiusExpr(selectedId: string): ExpressionSpecification {
  return [
    "case",
    ["==", ["get", "id"], selectedId],
    12.5,
    ["==", ["get", "kind"], "club_field"],
    10,
    ["==", ["get", "tier"], "nofly"],
    7.5,
    9,
  ];
}

function spotStrokeColorExpr(selectedId: string): ExpressionSpecification {
  return [
    "case",
    ["==", ["get", "id"], selectedId],
    COLORS.ink,
    COLORS.surface,
  ];
}

function spotStrokeWidthExpr(selectedId: string): ExpressionSpecification {
  return ["case", ["==", ["get", "id"], selectedId], 3, 1.8];
}

function buildSpotsCircleLayer(selectedId: string): LayerSpecification {
  return {
    id: MAP_LAYERS.spotsCircle,
    type: "circle",
    source: MAP_SOURCES.spots,
    paint: {
      "circle-radius": spotRadiusExpr(selectedId),
      "circle-color": SPOT_CIRCLE_COLOR,
      "circle-stroke-color": spotStrokeColorExpr(selectedId),
      "circle-stroke-width": spotStrokeWidthExpr(selectedId),
      "circle-opacity": ["case", ["==", ["get", "tier"], "nofly"], 0.85, 0.96],
    },
  };
}

/** Project spots to the minimal GeoJSON properties MapLibre reads (id, kind, tier). */
export function spotsFeatureCollection(
  spots: SpotFeature[],
): FeatureCollection<Point> {
  return {
    type: "FeatureCollection",
    features: spots.map((spot) => ({
      type: "Feature",
      geometry: {
        type: "Point",
        coordinates: spot.geometry.coordinates,
      },
      properties: {
        id: spot.properties.id,
        kind: spot.properties.kind,
        tier: spot.properties.tier,
      },
    })),
  };
}

/** Pure MapLibre layer specs for the selected clear-radius circle and spot markers. */
export function buildSpotLayers(selectedId: string): LayerSpecification[] {
  return [
    SELECTED_CIRCLE_FILL_LAYER,
    SELECTED_CIRCLE_LINE_LAYER,
    buildSpotsCircleLayer(selectedId),
    SPOTS_GLYPH_LAYER,
  ];
}

function updateSpotHighlight(map: maplibregl.Map, selectedId: string): void {
  if (!map.getLayer(MAP_LAYERS.spotsCircle)) return;
  map.setPaintProperty(
    MAP_LAYERS.spotsCircle,
    "circle-radius",
    spotRadiusExpr(selectedId),
  );
  map.setPaintProperty(
    MAP_LAYERS.spotsCircle,
    "circle-stroke-color",
    spotStrokeColorExpr(selectedId),
  );
  map.setPaintProperty(
    MAP_LAYERS.spotsCircle,
    "circle-stroke-width",
    spotStrokeWidthExpr(selectedId),
  );
}

function updateSelectedCircle(
  map: maplibregl.Map,
  spot: SpotFeature | null,
): void {
  if (!spot || spot.properties.clearRadiusM <= 0) {
    setGeoJsonData(map, MAP_SOURCES.selectedCircle, emptyFeatureCollection());
    return;
  }
  const [lon, lat] = spot.geometry.coordinates;
  const circlePolygon = createCirclePolygon(
    lon,
    lat,
    spot.properties.clearRadiusM,
  );
  const color = spotMarkerColor(spot.properties.tier, spot.properties.kind);
  map.setPaintProperty(MAP_LAYERS.selectedCircleFill, "fill-color", color);
  map.setPaintProperty(MAP_LAYERS.selectedCircleLine, "line-color", color);
  setGeoJsonData(map, MAP_SOURCES.selectedCircle, {
    type: "FeatureCollection",
    features: [circlePolygon],
  });
}

function flyToSpot(map: maplibregl.Map, spot: SpotFeature | null): void {
  if (!spot) return;
  const [lon, lat] = spot.geometry.coordinates;
  map.flyTo({
    center: [lon, lat],
    zoom: Math.max(map.getZoom(), 14.2),
    duration: 600,
  });
}

/** Update marker selection highlight, clear-radius circle polygon, and camera focus. */
export function syncSelectedSpot(
  map: maplibregl.Map,
  selectedSpot: SpotFeature | null,
): void {
  updateSpotHighlight(map, selectedSpot?.properties.id ?? "");
  updateSelectedCircle(map, selectedSpot);
  flyToSpot(map, selectedSpot);
}
