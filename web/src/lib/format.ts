/** Shared spot metric formatters used across SpotList and SpotMetrics. */

export function formatFaaCeiling(ceilingFt: number | null | undefined): string {
  if (ceilingFt === null || ceilingFt === undefined) {
    return "400 ft (uncontrolled)";
  }
  if (ceilingFt === 0) return "0 ft (no-fly)";
  return `${ceilingFt} ft | LAANC`;
}

export function formatClearDiameter(clearRadiusM: number): string {
  if (clearRadiusM <= 0) return "N/A";
  return `~${Math.round(clearRadiusM * 2)} m clear`;
}
