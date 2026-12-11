import type { TierFilter } from "../components/TopBar";
import type { DroneClass } from "./flyability";

/** Shareable app state synced to window.location.hash (#spot=...&class=...&now=...&filter=...). */
export interface AppUrlState {
  spotId: string | null; // Selected spot ID from #spot
  droneClass: DroneClass; // Defaults to "mini" when omitted from hash
  flyableNow: boolean; // True when #now=1
  filter: TierFilter; // Defaults to "all" when omitted from hash
}

const VALID_FILTERS = new Set<TierFilter>([
  "all",
  "great",
  "ok",
  "club",
  "nofly",
]);

export function parseHashState(hash: string): AppUrlState {
  const cleaned = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(cleaned);

  const rawSpot = params.get("spot");
  const spotId = rawSpot && rawSpot.trim() ? rawSpot.trim() : null;

  const rawClass = params.get("class");
  const droneClass: DroneClass = rawClass === "standard" ? "standard" : "mini";

  const flyableNow = params.get("now") === "1";

  const rawFilter = params.get("filter") as TierFilter | null;
  const filter: TierFilter =
    rawFilter && VALID_FILTERS.has(rawFilter) ? rawFilter : "all";

  return { spotId, droneClass, flyableNow, filter };
}

export function serializeHashState(state: AppUrlState): string {
  const params = new URLSearchParams();
  if (state.spotId) params.set("spot", state.spotId);
  if (state.droneClass !== "mini") params.set("class", state.droneClass);
  if (state.flyableNow) params.set("now", "1");
  if (state.filter !== "all") params.set("filter", state.filter);
  const str = params.toString();
  return str ? `#${str}` : "";
}
