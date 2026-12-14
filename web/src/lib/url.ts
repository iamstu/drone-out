import type { TierFilter } from "../components/TopBar";
import { DEFAULT_CITY_SLUG, isCitySlug, type CitySlug } from "./cities";
import type { DroneClass } from "./flyability";

/** Shareable app state synced to window.location.hash (#city=...&spot=...&class=...&now=...&filter=...). */
export interface AppUrlState {
  city: CitySlug; // Active city dataset slug; defaults to "foco" when omitted
  spotId: string | null; // Selected spot ID from #spot
  droneClass: DroneClass; // Defaults to "mini" when omitted from hash
  flyableNow: boolean; // True when #now=1
  filter: TierFilter; // Defaults to "all" when omitted from hash
}

const VALID_FILTERS: readonly TierFilter[] = [
  "all",
  "great",
  "ok",
  "club",
  "nofly",
];

function isTierFilter(value: string | null): value is TierFilter {
  return value !== null && VALID_FILTERS.some((option) => option === value);
}

export function parseHashState(hash: string): AppUrlState {
  const cleaned = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(cleaned);

  const rawCity = params.get("city");
  const city: CitySlug = isCitySlug(rawCity) ? rawCity : DEFAULT_CITY_SLUG;
  const rawSpot = params.get("spot");
  const spotId = rawSpot && rawSpot.trim() ? rawSpot.trim() : null;
  const droneClass: DroneClass =
    params.get("class") === "standard" ? "standard" : "mini";
  const flyableNow = params.get("now") === "1";
  const rawFilter = params.get("filter");
  const filter: TierFilter = isTierFilter(rawFilter) ? rawFilter : "all";

  return { city, spotId, droneClass, flyableNow, filter };
}

export function serializeHashState(state: AppUrlState): string {
  const params = new URLSearchParams();
  if (state.city !== DEFAULT_CITY_SLUG) params.set("city", state.city);
  if (state.spotId) params.set("spot", state.spotId);
  if (state.droneClass !== "mini") params.set("class", state.droneClass);
  if (state.flyableNow) params.set("now", "1");
  if (state.filter !== "all") params.set("filter", state.filter);
  const serialized = params.toString();
  return serialized ? `#${serialized}` : "";
}
