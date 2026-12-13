import type { TierFilter } from "../components/TopBar";
import type { SpotFeature } from "../types/spot";
import { evaluateHourFlyability, type DroneClass } from "./flyability";
import { gridKey, type GridForecast } from "./wind";

export type SortMode = "score" | "distance";

interface SpotFilterOptions {
  filter: TierFilter;
  query: string;
  flyableNow: boolean;
  forecasts: Record<string, GridForecast>;
  droneClass: DroneClass;
  sortMode: SortMode;
  distancesById: Record<string, number>;
  hasLocation: boolean;
}

const TIER_MATCH: Record<TierFilter, (spot: SpotFeature) => boolean> = {
  all: () => true,
  great: (spot) => spot.properties.tier === "great",
  ok: (spot) => spot.properties.tier === "ok",
  club: (spot) => spot.properties.kind === "club_field",
  nofly: (spot) => spot.properties.tier === "nofly",
};

/** Count spots per TopBar filter pill. */
export function countSpotsByFilter(
  spots: SpotFeature[],
): Record<TierFilter, number> {
  return {
    all: spots.length,
    great: spots.filter(TIER_MATCH.great).length,
    ok: spots.filter(TIER_MATCH.ok).length,
    club: spots.filter(TIER_MATCH.club).length,
    nofly: spots.filter(TIER_MATCH.nofly).length,
  };
}

function passesFlyableNow(
  spot: SpotFeature,
  options: SpotFilterOptions,
): boolean {
  if (!options.flyableNow) return true;
  if (spot.properties.tier === "nofly") return false;
  const nowHour = options.forecasts[gridKey(spot.properties.nwsGrid)]?.hours[0];
  return (
    !nowHour ||
    evaluateHourFlyability(nowHour, options.droneClass).status !== "nofly"
  );
}

/** Filter spots by tier, search query, and live wind, then sort by score or nearest distance. */
export function filterAndSortSpots(
  spots: SpotFeature[],
  options: SpotFilterOptions,
): SpotFeature[] {
  const search = options.query.trim().toLowerCase();
  const filtered = spots.filter(
    (spot) =>
      TIER_MATCH[options.filter](spot) &&
      passesFlyableNow(spot, options) &&
      (!search || spot.properties.name.toLowerCase().includes(search)),
  );
  if (options.sortMode !== "distance" || !options.hasLocation) return filtered;
  return [...filtered].sort(
    (left, right) =>
      (options.distancesById[left.properties.id] ?? Infinity) -
      (options.distancesById[right.properties.id] ?? Infinity),
  );
}
