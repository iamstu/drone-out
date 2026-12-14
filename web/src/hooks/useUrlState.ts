import { useEffect, useState } from "react";
import type { TierFilter } from "../components/TopBar";
import type { CitySlug } from "../lib/cities";
import type { DroneClass } from "../lib/flyability";
import {
  parseHashState,
  serializeHashState,
  type AppUrlState,
} from "../lib/url";

function replaceUrlHash(state: AppUrlState): void {
  const nextHash = serializeHashState(state);
  if (window.location.hash === nextHash) return;
  const nextUrl = `${window.location.pathname}${window.location.search}${nextHash}`;
  window.history.replaceState(null, "", nextUrl);
}

interface UrlStateControls {
  city: CitySlug;
  setCity: (city: CitySlug) => void;
  selectedId: string | null;
  setSelectedId: (spotId: string | null) => void;
  filter: TierFilter;
  setFilter: (filter: TierFilter) => void;
  droneClass: DroneClass;
  setDroneClass: (droneClass: DroneClass) => void;
  flyableNow: boolean;
  setFlyableNow: (flyableNow: boolean) => void;
}

/** Manage shareable app controls backed by window.location.hash and browser history navigation. */
export function useUrlState(): UrlStateControls {
  const [urlState, setUrlState] = useState<AppUrlState>(() =>
    parseHashState(window.location.hash),
  );

  const updateUrlState = (patch: Partial<AppUrlState>): void => {
    const next = { ...urlState, ...patch };
    setUrlState(next);
    replaceUrlHash(next);
  };

  useEffect(() => {
    const onHashChange = (): void => {
      setUrlState(parseHashState(window.location.hash));
    };
    window.addEventListener("hashchange", onHashChange);
    return (): void => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return {
    city: urlState.city,
    setCity: (city: CitySlug): void => updateUrlState({ city, spotId: null }),
    selectedId: urlState.spotId,
    setSelectedId: (spotId: string | null): void => updateUrlState({ spotId }),
    filter: urlState.filter,
    setFilter: (filter: TierFilter): void => updateUrlState({ filter }),
    droneClass: urlState.droneClass,
    setDroneClass: (droneClass: DroneClass): void =>
      updateUrlState({ droneClass }),
    flyableNow: urlState.flyableNow,
    setFlyableNow: (flyableNow: boolean): void =>
      updateUrlState({ flyableNow }),
  };
}
