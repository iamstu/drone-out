export type DroneClass = "mini" | "standard";
export type WindStatus = "good" | "marginal" | "nofly";

export const WIND_LIMITS_MPH: Record<
  DroneClass,
  { goodMax: number; marginalMax: number }
> = {
  mini: { goodMax: 12, marginalMax: 18 },
  standard: { goodMax: 18, marginalMax: 25 },
};

export function evaluateGustMph(
  gustMph: number,
  droneClass: DroneClass,
): WindStatus {
  const limits = WIND_LIMITS_MPH[droneClass];
  if (gustMph < limits.goodMax) return "good";
  if (gustMph <= limits.marginalMax) return "marginal";
  return "nofly";
}
