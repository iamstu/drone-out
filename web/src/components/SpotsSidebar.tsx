import type { ReactElement } from "react";
import type { DataMeta } from "../hooks/useSpots";
import type { GridWindEntry } from "../hooks/useWind";
import type { SortMode } from "../lib/filterSpots";
import type { DroneClass } from "../lib/flyability";
import type { GridForecast } from "../lib/wind";
import type { NwsGrid, SpotFeature } from "../types/spot";
import { SpotList } from "./SpotList";
import { SpotSheet } from "./SpotSheet";
import styles from "./SpotsSidebar.module.css";

export type MobileSheetMode = "peek" | "half" | "full";

const NEXT_SHEET_MODE: Record<MobileSheetMode, MobileSheetMode> = {
  peek: "half",
  half: "full",
  full: "peek",
};

const SHEET_MODE_CLASS: Record<MobileSheetMode, string> = {
  peek: styles.sheetPeek ?? "",
  half: styles.sheetHalf ?? "",
  full: styles.sheetFull ?? "",
};

function sheetHandleLabel(mode: MobileSheetMode, count: number): string {
  const labels: Record<MobileSheetMode, string> = {
    full: "Show map",
    peek: `Expand spots (${count})`,
    half: "Expand full sheet",
  };
  return labels[mode];
}

interface SidebarListProps {
  filteredSpots: SpotFeature[];
  totalCount: number;
  flyableNow: boolean;
  sortMode: SortMode;
  onSortModeChange: (mode: SortMode) => void;
  onSelectSpot: (spotId: string) => void;
}

interface SidebarSelectionProps {
  spot: SpotFeature | null;
  windEntry: GridWindEntry | undefined;
  onClose: () => void;
}

interface SidebarWindProps {
  forecasts: Record<string, GridForecast>;
  droneClass: DroneClass;
  apiUnavailable: boolean;
  onRetry: (grid: NwsGrid) => void;
}

interface SidebarLocationProps {
  hasLocation: boolean;
  error: string | null;
  distancesById: Record<string, number>;
}

interface SpotsSidebarProps {
  mobileSheet: MobileSheetMode;
  onChangeSheet: (next: MobileSheetMode) => void;
  list: SidebarListProps;
  selection: SidebarSelectionProps;
  wind: SidebarWindProps;
  location: SidebarLocationProps;
  meta: DataMeta | null;
}

export function SpotsSidebar({
  mobileSheet,
  onChangeSheet,
  list,
  selection,
  wind,
  location,
  meta,
}: SpotsSidebarProps): ReactElement {
  const selectedSpot = selection.spot;
  return (
    <aside
      className={`${styles.sidebar} ${SHEET_MODE_CLASS[mobileSheet]}`}
      aria-label="Spots panel"
    >
      <button
        type="button"
        className={styles.sheetHandle}
        onClick={() => onChangeSheet(NEXT_SHEET_MODE[mobileSheet])}
        aria-label="Resize spots sheet"
      >
        <span className={styles.grabber} aria-hidden="true" />
        <span className={styles.handleLabel}>
          {sheetHandleLabel(mobileSheet, list.filteredSpots.length)}
        </span>
      </button>

      <div className={styles.sheetBody}>
        {wind.apiUnavailable && (
          <div className={styles.windBanner} role="status">
            Wind unavailable - showing static suitability scores without live
            wind.
          </div>
        )}

        {location.error && (
          <div className={styles.geoBanner} role="status">
            {location.error}
          </div>
        )}

        {selectedSpot ? (
          <SpotSheet
            spot={selectedSpot}
            onClose={selection.onClose}
            droneClass={wind.droneClass}
            windEntry={selection.windEntry}
            onRetryWind={() => wind.onRetry(selectedSpot.properties.nwsGrid)}
            distanceM={
              location.distancesById[selectedSpot.properties.id] ?? null
            }
          />
        ) : (
          <>
            <div className={styles.listHeader}>
              <span>
                Showing <strong>{list.filteredSpots.length}</strong> of{" "}
                {list.totalCount}
                {list.flyableNow ? " (flyable now)" : ""}
              </span>
              {location.hasLocation ? (
                <div
                  className={styles.sortToggle}
                  role="group"
                  aria-label="Sort spots"
                >
                  <button
                    type="button"
                    className={list.sortMode === "score" ? styles.sortOn : ""}
                    onClick={() => list.onSortModeChange("score")}
                  >
                    Top score
                  </button>
                  <button
                    type="button"
                    className={
                      list.sortMode === "distance" ? styles.sortOn : ""
                    }
                    onClick={() => list.onSortModeChange("distance")}
                  >
                    Nearest
                  </button>
                </div>
              ) : (
                meta && (
                  <span className={styles.release}>
                    Overture {meta.overtureRelease}
                  </span>
                )
              )}
            </div>
            <SpotList
              spots={list.filteredSpots}
              onSelect={list.onSelectSpot}
              forecasts={wind.forecasts}
              droneClass={wind.droneClass}
              distancesById={location.distancesById}
            />
          </>
        )}
      </div>
    </aside>
  );
}
