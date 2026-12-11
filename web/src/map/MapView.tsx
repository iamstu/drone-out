import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import { Protocol } from "pmtiles";
import type { FeatureCollection } from "geojson";
import { buildOvertureBasemapStyle } from "./basemapStyle";
import { createCirclePolygon } from "../lib/distance";
import { CLUB_FIELD_COLOR, TIER_META } from "../lib/tiers";
import type { SpotFeature } from "../types/spot";
import styles from "./MapView.module.css";

const FOCO_CENTER: [number, number] = [-105.075, 40.565];
const FOCO_ZOOM = 11.6;

let pmtilesRegistered = false;
function ensurePmtilesProtocol() {
  if (pmtilesRegistered) return;
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  pmtilesRegistered = true;
}

interface MapViewProps {
  tilesBaseUrl: string;
  spots: SpotFeature[];
  overlays: FeatureCollection | null;
  selectedSpot: SpotFeature | null;
  onSelectSpot: (spotId: string) => void;
}

function emptyFc(): FeatureCollection {
  return { type: "FeatureCollection", features: [] };
}

export function MapView({
  tilesBaseUrl,
  spots,
  overlays,
  selectedSpot,
  onSelectSpot,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);
  const onSelectRef = useRef(onSelectSpot);
  onSelectRef.current = onSelectSpot;

  const spotsRef = useRef(spots);
  spotsRef.current = spots;
  const overlaysRef = useRef(overlays);
  overlaysRef.current = overlays;
  const selectedRef = useRef(selectedSpot);
  selectedRef.current = selectedSpot;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    ensurePmtilesProtocol();
    const map = new maplibregl.Map({
      container,
      style: buildOvertureBasemapStyle(tilesBaseUrl),
      center: FOCO_CENTER,
      zoom: FOCO_ZOOM,
      minZoom: 9.5,
      maxZoom: 17.5,
      attributionControl: { compact: true },
    });

    map.addControl(
      new maplibregl.NavigationControl({ showCompass: true }),
      "top-right",
    );

    map.on("load", () => {
      loadedRef.current = true;

      // Overlays (protected areas, FAA grids, stadium 3 NM ring)
      map.addSource("overlays", {
        type: "geojson",
        data: overlaysRef.current ?? emptyFc(),
      });

      map.addLayer({
        id: "overlay-protected-fill",
        type: "fill",
        source: "overlays",
        filter: ["==", ["get", "layer"], "protected"],
        paint: {
          "fill-color": "#94a3b8",
          "fill-opacity": 0.14,
        },
      });
      map.addLayer({
        id: "overlay-protected-outline",
        type: "line",
        source: "overlays",
        filter: ["==", ["get", "layer"], "protected"],
        paint: {
          "line-color": "#64748b",
          "line-width": 1.2,
          "line-dasharray": [3, 2],
        },
      });

      map.addLayer({
        id: "overlay-faa-line",
        type: "line",
        source: "overlays",
        filter: ["==", ["get", "layer"], "faa_grid"],
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "ceilingFt"], 0],
            "#dc2626",
            "#2563eb",
          ],
          "line-opacity": 0.45,
          "line-width": 1,
        },
      });
      map.addLayer({
        id: "overlay-faa-fill-zero",
        type: "fill",
        source: "overlays",
        filter: [
          "all",
          ["==", ["get", "layer"], "faa_grid"],
          ["==", ["get", "ceilingFt"], 0],
        ],
        paint: {
          "fill-color": "#dc2626",
          "fill-opacity": 0.12,
        },
      });

      map.addLayer({
        id: "overlay-stadium-ring",
        type: "line",
        source: "overlays",
        filter: ["==", ["get", "layer"], "stadium_ring"],
        paint: {
          "line-color": "#9333ea",
          "line-opacity": 0.4,
          "line-width": 1.5,
          "line-dasharray": [6, 4],
        },
      });

      // Selected spot's metric clear-radius circle
      map.addSource("selected-circle", {
        type: "geojson",
        data: emptyFc(),
      });
      map.addLayer({
        id: "selected-circle-fill",
        type: "fill",
        source: "selected-circle",
        paint: {
          "fill-color": "#15803d",
          "fill-opacity": 0.18,
        },
      });
      map.addLayer({
        id: "selected-circle-line",
        type: "line",
        source: "selected-circle",
        paint: {
          "line-color": "#15803d",
          "line-width": 2.5,
          "line-dasharray": [4, 2],
        },
      });

      // Launch spots
      map.addSource("spots", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: spotsRef.current,
        } as unknown as FeatureCollection,
      });

      map.addLayer({
        id: "spots-circle",
        type: "circle",
        source: "spots",
        paint: {
          "circle-radius": [
            "case",
            ["==", ["get", "id"], selectedRef.current?.properties.id ?? ""],
            12,
            ["==", ["get", "kind"], "club_field"],
            10,
            ["==", ["get", "tier"], "nofly"],
            7.5,
            9,
          ],
          "circle-color": [
            "case",
            [
              "all",
              ["==", ["get", "kind"], "club_field"],
              ["!=", ["get", "tier"], "nofly"],
            ],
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
          ],
          "circle-stroke-color": [
            "case",
            ["==", ["get", "id"], selectedRef.current?.properties.id ?? ""],
            "#0f172a",
            "#ffffff",
          ],
          "circle-stroke-width": [
            "case",
            ["==", ["get", "id"], selectedRef.current?.properties.id ?? ""],
            3,
            1.8,
          ],
          "circle-opacity": [
            "case",
            ["==", ["get", "tier"], "nofly"],
            0.85,
            0.96,
          ],
        },
      });

      // Accessible non-color glyph inside each spot marker
      map.addLayer({
        id: "spots-glyph",
        type: "symbol",
        source: "spots",
        layout: {
          "text-field": [
            "case",
            [
              "all",
              ["==", ["get", "kind"], "club_field"],
              ["!=", ["get", "tier"], "nofly"],
            ],
            "★",
            [
              "match",
              ["get", "tier"],
              "great",
              "✓",
              "ok",
              "!",
              "poor",
              "−",
              "✕",
            ],
          ],
          "text-font": ["Noto Sans Medium"],
          "text-size": 10,
          "text-allow-overlap": true,
          "text-ignore-placement": true,
        },
        paint: {
          "text-color": "#ffffff",
        },
      });

      map.on("click", "spots-circle", (e) => {
        const hit = e.features?.[0];
        const spotId = hit?.properties?.id;
        if (typeof spotId === "string") {
          onSelectRef.current(spotId);
        }
      });

      map.on("mouseenter", "spots-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "spots-circle", () => {
        map.getCanvas().style.cursor = "";
      });
    });

    mapRef.current = map;
    return () => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, [tilesBaseUrl]);

  // Keep filtered spots synced
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const src = map.getSource("spots") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData({
        type: "FeatureCollection",
        features: spots,
      } as unknown as FeatureCollection);
    }
  }, [spots]);

  // Keep overlays synced
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !overlays) return;
    const src = map.getSource("overlays") as
      | maplibregl.GeoJSONSource
      | undefined;
    if (src) {
      src.setData(overlays);
    }
  }, [overlays]);

  // Highlight selected spot + draw metric clear-radius circle + fly to spot
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;

    const selectedId = selectedSpot?.properties.id ?? "";
    if (map.getLayer("spots-circle")) {
      map.setPaintProperty("spots-circle", "circle-radius", [
        "case",
        ["==", ["get", "id"], selectedId],
        12.5,
        ["==", ["get", "kind"], "club_field"],
        10,
        ["==", ["get", "tier"], "nofly"],
        7.5,
        9,
      ]);
      map.setPaintProperty("spots-circle", "circle-stroke-color", [
        "case",
        ["==", ["get", "id"], selectedId],
        "#0f172a",
        "#ffffff",
      ]);
      map.setPaintProperty("spots-circle", "circle-stroke-width", [
        "case",
        ["==", ["get", "id"], selectedId],
        3,
        1.8,
      ]);
    }

    const circleSrc = map.getSource("selected-circle") as
      | maplibregl.GeoJSONSource
      | undefined;
    if (circleSrc) {
      if (selectedSpot && selectedSpot.properties.clearRadiusM > 0) {
        const [lon, lat] = selectedSpot.geometry.coordinates;
        const poly = createCirclePolygon(
          lon,
          lat,
          selectedSpot.properties.clearRadiusM,
        );
        const color =
          selectedSpot.properties.tier === "nofly"
            ? TIER_META.nofly.color
            : selectedSpot.properties.kind === "club_field"
              ? CLUB_FIELD_COLOR
              : TIER_META[selectedSpot.properties.tier].color;
        map.setPaintProperty("selected-circle-fill", "fill-color", color);
        map.setPaintProperty("selected-circle-line", "line-color", color);
        circleSrc.setData({ type: "FeatureCollection", features: [poly] });
      } else {
        circleSrc.setData(emptyFc());
      }
    }

    if (selectedSpot) {
      const [lon, lat] = selectedSpot.geometry.coordinates;
      const targetZoom = Math.max(map.getZoom(), 14.2);
      map.flyTo({ center: [lon, lat], zoom: targetZoom, duration: 600 });
    }
  }, [selectedSpot]);

  return (
    <div
      ref={containerRef}
      className={styles.map}
      role="region"
      aria-label="Fort Collins drone launch spots map"
    />
  );
}
