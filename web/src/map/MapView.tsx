import { useEffect, useRef, type ReactElement, type RefObject } from "react";
import maplibregl from "maplibre-gl";
import type { StyleSpecification } from "maplibre-gl";
import { Protocol } from "pmtiles";
import type { FeatureCollection } from "geojson";
import type { LayerVisibility } from "../components/LayerToggle";
import type { UserLocation } from "../hooks/useGeolocation";
import type { CityConfig } from "../lib/cities";
import { MAP_LAYERS, MAP_SOURCES } from "../lib/constants";
import { distanceMeters } from "../lib/distance";
import type { SpotFeature } from "../types/spot";
import { buildOvertureBasemapStyle } from "./basemapStyle";
import {
  OBSTACLE_LAYERS,
  OVERLAY_LAYERS,
  USER_LOCATION_LAYERS,
  applyLayerVisibility,
  emptyFeatureCollection,
  setGeoJsonData,
} from "./overlayLayers";
import {
  buildSpotLayers,
  spotsFeatureCollection,
  syncSelectedSpot,
} from "./spotLayers";
import styles from "./MapView.module.css";

const AUTO_PAN_MAX_DIST_M = 50_000;

let pmtilesRegistered = false;
function ensurePmtilesProtocol(): void {
  if (pmtilesRegistered) return;
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  pmtilesRegistered = true;
}

/** Compose the complete MapLibre style declaratively (no imperative addSource/addLayer). */
function buildInitialMapStyle(
  tilesBaseUrl: string,
  overlays: FeatureCollection | null,
  spots: SpotFeature[],
  selectedId: string,
): StyleSpecification {
  const base = buildOvertureBasemapStyle(tilesBaseUrl);
  return {
    ...base,
    sources: {
      ...base.sources,
      [MAP_SOURCES.overlays]: {
        type: "geojson",
        data: overlays ?? emptyFeatureCollection(),
      },
      [MAP_SOURCES.userLocation]: {
        type: "geojson",
        data: emptyFeatureCollection(),
      },
      [MAP_SOURCES.selectedCircle]: {
        type: "geojson",
        data: emptyFeatureCollection(),
      },
      [MAP_SOURCES.spots]: {
        type: "geojson",
        data: spotsFeatureCollection(spots),
      },
    },
    layers: [
      ...base.layers,
      ...OBSTACLE_LAYERS,
      ...OVERLAY_LAYERS,
      ...USER_LOCATION_LAYERS,
      ...buildSpotLayers(selectedId),
    ],
  };
}

function bindSpotInteractions(
  map: maplibregl.Map,
  latestRef: RefObject<MapViewProps>,
): void {
  map.on("click", MAP_LAYERS.spotsCircle, (event) => {
    const spotId: unknown = event.features?.[0]?.properties.id;
    if (typeof spotId === "string") latestRef.current.onSelectSpot(spotId);
  });
  map.on("mouseenter", MAP_LAYERS.spotsCircle, () => {
    map.getCanvas().style.cursor = "pointer";
  });
  map.on("mouseleave", MAP_LAYERS.spotsCircle, () => {
    map.getCanvas().style.cursor = "";
  });
}

function collapseAttribution(container: HTMLElement): void {
  const attrib = container.querySelector(".maplibregl-ctrl-attrib");
  if (!attrib) return;
  attrib.classList.remove("maplibregl-compact-show");
  attrib.removeAttribute("open");
}

function userLocationCollection(location: UserLocation): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates: [location.lon, location.lat] },
      },
    ],
  };
}

function syncUserLocation(
  map: maplibregl.Map,
  location: UserLocation | null,
  cityCenter: [number, number],
): void {
  if (!location) {
    setGeoJsonData(map, MAP_SOURCES.userLocation, emptyFeatureCollection());
    return;
  }
  setGeoJsonData(
    map,
    MAP_SOURCES.userLocation,
    userLocationCollection(location),
  );
  // Only auto-pan if within 50 km of the active city so remote reviewers stay on the city.
  const distanceFromCityM = distanceMeters(
    location.lon,
    location.lat,
    cityCenter[0],
    cityCenter[1],
  );
  if (distanceFromCityM < AUTO_PAN_MAX_DIST_M) {
    map.flyTo({
      center: [location.lon, location.lat],
      zoom: Math.max(map.getZoom(), 13),
      duration: 600,
    });
  }
}

interface MapViewProps {
  city: CityConfig;
  tilesBaseUrl: string;
  spots: SpotFeature[];
  overlays: FeatureCollection | null;
  selectedSpot: SpotFeature | null;
  onSelectSpot: (spotId: string) => void;
  layers: LayerVisibility;
  userLocation: UserLocation | null;
}

export function MapView(props: MapViewProps): ReactElement {
  const {
    city,
    tilesBaseUrl,
    spots,
    overlays,
    selectedSpot,
    layers,
    userLocation,
  } = props;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);
  const latestRef = useRef<MapViewProps>(props);

  useEffect(() => {
    latestRef.current = props;
  });

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    ensurePmtilesProtocol();
    const initial = latestRef.current;
    const map = new maplibregl.Map({
      container,
      style: buildInitialMapStyle(
        tilesBaseUrl,
        initial.overlays,
        initial.spots,
        initial.selectedSpot?.properties.id ?? "",
      ),
      center: initial.city.center,
      zoom: initial.city.defaultZoom,
      minZoom: 9.5,
      maxZoom: 17.5,
      attributionControl: false,
    });
    map.addControl(
      new maplibregl.NavigationControl({ showCompass: true }),
      "top-right",
    );
    map.addControl(
      new maplibregl.AttributionControl({ compact: true }),
      "top-right",
    );

    map.on("load", () => {
      loadedRef.current = true;
      collapseAttribution(container);
      const latest = latestRef.current;
      setGeoJsonData(
        map,
        MAP_SOURCES.spots,
        spotsFeatureCollection(latest.spots),
      );
      if (latest.overlays) {
        setGeoJsonData(map, MAP_SOURCES.overlays, latest.overlays);
      }
      applyLayerVisibility(map, latest.layers);
      if (latest.selectedSpot) syncSelectedSpot(map, latest.selectedSpot);
      if (latest.userLocation) {
        syncUserLocation(map, latest.userLocation, latest.city.center);
      }
      bindSpotInteractions(map, latestRef);
    });

    mapRef.current = map;
    return (): void => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, [tilesBaseUrl]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      applyLayerVisibility(mapRef.current, layers);
    }
  }, [layers]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      setGeoJsonData(
        mapRef.current,
        MAP_SOURCES.spots,
        spotsFeatureCollection(spots),
      );
    }
  }, [spots]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      setGeoJsonData(
        mapRef.current,
        MAP_SOURCES.overlays,
        overlays ?? emptyFeatureCollection(),
      );
    }
  }, [overlays]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      mapRef.current.flyTo({
        center: city.center,
        zoom: city.defaultZoom,
        duration: 900,
      });
    }
  }, [city]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      syncUserLocation(mapRef.current, userLocation, city.center);
    }
  }, [userLocation, city.center]);

  useEffect(() => {
    if (mapRef.current && loadedRef.current) {
      syncSelectedSpot(mapRef.current, selectedSpot);
    }
  }, [selectedSpot]);

  return (
    <div
      ref={containerRef}
      className={styles.map}
      role="region"
      aria-label={`${city.name} drone launch spots map`}
    />
  );
}
