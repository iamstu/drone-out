/** Supported metropolitan datasets bundled in web/public/data/<slug>/. */
export type CitySlug = "foco" | "sf" | "austin";

export interface CityConfig {
  slug: CitySlug;
  name: string;
  state: string;
  displayName: string;
  center: [number, number]; // [lon, lat] initial map center
  defaultZoom: number;
}

const FOCO_CITY: CityConfig = {
  slug: "foco",
  name: "Fort Collins",
  state: "CO",
  displayName: "Fort Collins, CO",
  center: [-105.075, 40.565],
  defaultZoom: 11.6,
};

const SF_CITY: CityConfig = {
  slug: "sf",
  name: "San Francisco",
  state: "CA",
  displayName: "San Francisco, CA",
  center: [-122.435, 37.765],
  defaultZoom: 12.0,
};

const AUSTIN_CITY: CityConfig = {
  slug: "austin",
  name: "Austin",
  state: "TX",
  displayName: "Austin, TX",
  center: [-97.743, 30.275],
  defaultZoom: 11.8,
};

export const DEFAULT_CITY_SLUG: CitySlug = "foco";

export const CITIES: readonly CityConfig[] = [FOCO_CITY, SF_CITY, AUSTIN_CITY];

export function isCitySlug(value: string | null): value is CitySlug {
  return value !== null && CITIES.some((city) => city.slug === value);
}

export function getCityBySlug(slug: CitySlug): CityConfig {
  return CITIES.find((city) => city.slug === slug) ?? FOCO_CITY;
}
