import type { Feature, Polygon } from "geojson";

const EARTH_RADIUS_M = 6_371_008.8;
const DEG_TO_RAD = Math.PI / 180;
const RAD_TO_DEG = 180 / Math.PI;

/** Great-circle distance in meters between two WGS84 points. */
export function distanceMeters(
  lon1: number,
  lat1: number,
  lon2: number,
  lat2: number,
): number {
  const dLat = (lat2 - lat1) * DEG_TO_RAD;
  const dLon = (lon2 - lon1) * DEG_TO_RAD;
  const haversine =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * DEG_TO_RAD) *
      Math.cos(lat2 * DEG_TO_RAD) *
      Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.sqrt(haversine));
}

/** Format a distance in meters as e.g. "120 m" or "1.4 km". */
export function formatDistanceM(meters: number): string {
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

/** Generate a GeoJSON circle polygon of `radiusM` meters around `(lon, lat)`. */
export function createCirclePolygon(
  lon: number,
  lat: number,
  radiusM: number,
  steps = 48,
): Feature<Polygon> {
  const coords: [number, number][] = [];
  const latRad = lat * DEG_TO_RAD;
  const angularDist = radiusM / EARTH_RADIUS_M;

  for (let step = 0; step <= steps; step++) {
    const bearing = (step / steps) * 2 * Math.PI;
    const destLat = Math.asin(
      Math.sin(latRad) * Math.cos(angularDist) +
        Math.cos(latRad) * Math.sin(angularDist) * Math.cos(bearing),
    );
    const destLon =
      lon * DEG_TO_RAD +
      Math.atan2(
        Math.sin(bearing) * Math.sin(angularDist) * Math.cos(latRad),
        Math.cos(angularDist) - Math.sin(latRad) * Math.sin(destLat),
      );
    coords.push([destLon * RAD_TO_DEG, destLat * RAD_TO_DEG]);
  }

  return {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [coords] },
  };
}
