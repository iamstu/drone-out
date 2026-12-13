import type { ReactElement } from "react";
import { formatDistanceM } from "../lib/distance";
import { formatClearDiameter, formatFaaCeiling } from "../lib/format";
import type { SpotProps } from "../types/spot";
import styles from "./SpotSheet.module.css";

interface SpotMetricsProps {
  props: SpotProps;
}

/** 2-column site details grid rendered inside SpotSheet. */
export function SpotMetrics({ props }: SpotMetricsProps): ReactElement {
  return (
    <dl className={styles.grid}>
      <div className={styles.metric}>
        <dt>Clear launch circle</dt>
        <dd>{formatClearDiameter(props.clearRadiusM)}</dd>
      </div>
      <div className={styles.metric}>
        <dt>FAA ceiling</dt>
        <dd>{formatFaaCeiling(props.faaCeilingFt)}</dd>
      </div>
      <div className={styles.metric}>
        <dt>Tallest bldg (&lt;100 m)</dt>
        <dd>
          {props.maxBldgH100m > 0
            ? `${props.maxBldgH100m.toFixed(0)} m${props.bldgHEstimated ? " (est.)" : ""}`
            : "None mapped"}
        </dd>
      </div>
      <div className={styles.metric}>
        <dt>Trees (&lt;50 m)</dt>
        <dd>{props.nTrees50m} mapped</dd>
      </div>
      <div className={styles.metric}>
        <dt>Nearest power line</dt>
        <dd>
          {typeof props.distPowerLineM === "number"
            ? formatDistanceM(props.distPowerLineM)
            : ">500 m"}
        </dd>
      </div>
      <div className={styles.metric}>
        <dt>Launch slope (p90)</dt>
        <dd>{props.slopeP90Deg.toFixed(1)}&deg;</dd>
      </div>
      <div className={styles.metric}>
        <dt>Ground surface</dt>
        <dd>{props.surface}</dd>
      </div>
      <div className={styles.metric}>
        <dt>NWS forecast cell</dt>
        <dd>
          {props.nwsGrid.office} {props.nwsGrid.x},{props.nwsGrid.y}
        </dd>
      </div>
    </dl>
  );
}
