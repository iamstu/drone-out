import type { StyleSpecification } from "maplibre-gl";
import {
  ATTRIBUTION,
  COLORS,
  MAP_FONTS,
  MAP_SOURCES,
  URLS,
} from "../lib/constants";

/**
 * Daylight outdoor MapLibre style built directly on Overture Maps PMTiles
 * (`base`, `buildings`, `transportation`).
 */
export function buildOvertureBasemapStyle(
  tilesBaseUrl: string,
): StyleSpecification {
  return {
    version: 8,
    name: "Drone Out - Overture Daylight",
    glyphs: URLS.protomapsGlyphs,
    sources: {
      [MAP_SOURCES.overtureBase]: {
        type: "vector",
        url: `pmtiles://${tilesBaseUrl}/base.pmtiles`,
        attribution: ATTRIBUTION,
      },
      [MAP_SOURCES.overtureBuildings]: {
        type: "vector",
        url: `pmtiles://${tilesBaseUrl}/buildings.pmtiles`,
      },
      [MAP_SOURCES.overtureTransportation]: {
        type: "vector",
        url: `pmtiles://${tilesBaseUrl}/transportation.pmtiles`,
      },
    },
    layers: [
      {
        id: "background",
        type: "background",
        paint: {
          "background-color": "#f3f2ed",
        },
      },
      // Land cover
      {
        id: "land-cover-forest",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_cover",
        filter: ["in", ["get", "subtype"], ["literal", ["forest", "shrub"]]],
        paint: {
          "fill-color": "#e2ecd9",
          "fill-opacity": 0.75,
        },
      },
      {
        id: "land-cover-grass",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_cover",
        filter: ["==", ["get", "subtype"], "grass"],
        paint: {
          "fill-color": "#e8f0de",
          "fill-opacity": 0.7,
        },
      },
      // Land use
      {
        id: "land-use-residential",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_use",
        filter: ["==", ["get", "subtype"], "residential"],
        paint: {
          "fill-color": "#eae8e2",
          "fill-opacity": 0.65,
        },
      },
      {
        id: "land-use-parks",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_use",
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["park", "recreation_ground", "grass", "meadow"]],
        ],
        paint: {
          "fill-color": "#d5ecc8",
          "fill-opacity": 0.85,
        },
      },
      {
        id: "land-use-pitch",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_use",
        filter: ["==", ["get", "class"], "pitch"],
        paint: {
          "fill-color": "#c0e4b0",
          "fill-opacity": 0.9,
        },
      },
      {
        id: "land-use-protected",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_use",
        filter: ["==", ["get", "subtype"], "protected"],
        paint: {
          "fill-color": "#e5e3cf",
          "fill-opacity": 0.65,
        },
      },
      {
        id: "land-use-golf",
        type: "fill",
        source: "overture_base",
        "source-layer": "land_use",
        filter: ["==", ["get", "subtype"], "golf"],
        paint: {
          "fill-color": "#d9ead3",
          "fill-opacity": 0.5,
        },
      },
      // Water
      {
        id: "water-fill",
        type: "fill",
        source: "overture_base",
        "source-layer": "water",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: {
          "fill-color": "#a8d4f0",
        },
      },
      {
        id: "water-line",
        type: "line",
        source: "overture_base",
        "source-layer": "water",
        filter: ["==", ["geometry-type"], "LineString"],
        paint: {
          "line-color": "#94c5e6",
          "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.8, 15, 2.5],
        },
      },
      // Buildings
      {
        id: "buildings-fill",
        type: "fill",
        source: "overture_buildings",
        "source-layer": "building",
        minzoom: 12.5,
        paint: {
          "fill-color": "#dddad2",
          "fill-outline-color": "#ccc8be",
          "fill-opacity": [
            "interpolate",
            ["linear"],
            ["zoom"],
            12.5,
            0.25,
            14,
            0.85,
          ],
        },
      },
      // Roads & trails
      {
        id: "roads-footway",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 13,
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["footway", "path", "cycleway", "track"]],
        ],
        paint: {
          "line-color": "#b8b3a6",
          "line-width": 1,
          "line-dasharray": [2, 2],
        },
      },
      {
        id: "roads-minor",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 11.5,
        filter: [
          "in",
          ["get", "class"],
          [
            "literal",
            ["residential", "service", "unclassified", "living_street"],
          ],
        ],
        paint: {
          "line-color": "#ffffff",
          "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.8, 15, 4.5],
        },
      },
      {
        id: "roads-tertiary-casing",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 10,
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["tertiary", "secondary"]],
        ],
        paint: {
          "line-color": "#d6d1c4",
          "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.8, 15, 8],
        },
      },
      {
        id: "roads-tertiary",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 10,
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["tertiary", "secondary"]],
        ],
        paint: {
          "line-color": "#ffffff",
          "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.1, 15, 6],
        },
      },
      {
        id: "roads-major-casing",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["primary", "trunk", "motorway"]],
        ],
        paint: {
          "line-color": "#c9b896",
          "line-width": ["interpolate", ["linear"], ["zoom"], 9, 2.2, 15, 11],
        },
      },
      {
        id: "roads-major",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        filter: [
          "in",
          ["get", "class"],
          ["literal", ["primary", "trunk", "motorway"]],
        ],
        paint: {
          "line-color": "#fff4d6",
          "line-width": ["interpolate", ["linear"], ["zoom"], 9, 1.4, 15, 8.5],
        },
      },
      {
        id: "rail",
        type: "line",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 11,
        filter: ["==", ["get", "subtype"], "rail"],
        paint: {
          "line-color": "#94a3b8",
          "line-width": 1.2,
          "line-dasharray": [4, 3],
        },
      },
      // Road labels
      {
        id: "road-labels",
        type: "symbol",
        source: "overture_transportation",
        "source-layer": "segment",
        minzoom: 12,
        filter: [
          "all",
          ["has", "@name"],
          [
            "in",
            ["get", "class"],
            [
              "literal",
              [
                "motorway",
                "trunk",
                "primary",
                "secondary",
                "tertiary",
                "residential",
              ],
            ],
          ],
        ],
        layout: {
          "symbol-placement": "line",
          "text-field": ["get", "@name"],
          "text-font": MAP_FONTS.regular,
          "text-size": ["interpolate", ["linear"], ["zoom"], 12, 10, 15, 12],
          "text-max-angle": 30,
        },
        paint: {
          "text-color": COLORS.inkMuted,
          "text-halo-color": COLORS.surface,
          "text-halo-width": 1.5,
        },
      },
      // Park & water labels
      {
        id: "park-labels",
        type: "symbol",
        source: "overture_base",
        "source-layer": "land_use",
        minzoom: 12,
        filter: [
          "all",
          ["has", "@name"],
          [
            "in",
            ["get", "class"],
            ["literal", ["park", "nature_reserve", "state_park"]],
          ],
        ],
        layout: {
          "text-field": ["get", "@name"],
          "text-font": MAP_FONTS.medium,
          "text-size": 11,
          "text-max-width": 10,
        },
        paint: {
          "text-color": "#365314",
          "text-halo-color": COLORS.haloWhite,
          "text-halo-width": 1.5,
        },
      },
    ],
  };
}
