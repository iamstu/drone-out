import type { HourlyWind } from "./wind";

export type DroneClass = "mini" | "standard";
export type WindStatus = "good" | "marginal" | "nofly";

export const DRONE_CLASS_META: Record<
  DroneClass,
  { label: string; subtitle: string; goodMax: number; marginalMax: number }
> = {
  mini: {
    label: "Mini",
    subtitle: "<250 g",
    goodMax: 12,
    marginalMax: 18,
  },
  standard: {
    label: "Standard",
    subtitle: "250–900 g",
    goodMax: 18,
    marginalMax: 25,
  },
};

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

export interface HourFlyability {
  status: WindStatus;
  effectiveMph: number | null;
  alerts: string[];
}

export function evaluateHourFlyability(
  hour: HourlyWind,
  droneClass: DroneClass,
): HourFlyability {
  const effectiveMph = hour.gustMph ?? hour.speedMph;
  const status: WindStatus =
    effectiveMph !== null
      ? evaluateGustMph(effectiveMph, droneClass)
      : "marginal";

  const alerts: string[] = [];
  if (hour.precipPct !== null && hour.precipPct >= 50) {
    alerts.push(
      `High precipitation chance (${hour.precipPct}%) — avoid flying in rain or snow.`,
    );
  }
  if (hour.tempF !== null && hour.tempF <= 32) {
    alerts.push(
      `Freezing (${hour.tempF}°F) — cold weather shortens drone battery life.`,
    );
  }

  return { status, effectiveMph, alerts };
}
