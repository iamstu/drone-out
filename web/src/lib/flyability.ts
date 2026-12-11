import type { HourlyWind } from "./wind";

export type DroneClass = "mini" | "standard";
export type WindStatus = "good" | "marginal" | "nofly";

/**
 * Surface-gust thresholds (mph) set below manufacturer max ratings (DJI Mini 4 Pro ~24 mph,
 * Air 3 ~27 mph) because NOAA/NWS reports wind at 33 ft AGL where speeds are typically
 * 20–40% lower than at 200–400 ft flight altitude, and pilots need headwind return margin.
 */
export const DRONE_CLASS_META: Record<
  DroneClass,
  { label: string; subtitle: string; goodMax: number; marginalMax: number }
> = {
  mini: {
    label: "Mini",
    subtitle: "<250 g",
    goodMax: 15,
    marginalMax: 20,
  },
  standard: {
    label: "Standard",
    subtitle: "250–900 g",
    goodMax: 18,
    marginalMax: 24,
  },
};

export function evaluateGustMph(
  gustMph: number,
  droneClass: DroneClass,
): WindStatus {
  const limits = DRONE_CLASS_META[droneClass];
  if (gustMph < limits.goodMax) return "good";
  if (gustMph <= limits.marginalMax) return "marginal";
  return "nofly";
}

/** Result of evaluating one NWS hourly slot against a drone class; drives WindStrip & Flyable now. */
export interface HourFlyability {
  status: WindStatus; // Classified from effectiveMph against DRONE_CLASS_META
  effectiveMph: number | null; // gustMph if provided by NWS, else sustained speedMph
  alerts: string[]; // Non-wind advisories (precipitation >=50%, freezing <=32°F)
}

export function evaluateHourFlyability(
  hour: HourlyWind,
  droneClass: DroneClass,
): HourFlyability {
  // NWS omits windGust on calm hours; fall back to sustained windSpeed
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
  // Consumer LiPo packs lose significant capacity and voltage stability at/below freezing
  if (hour.tempF !== null && hour.tempF <= 32) {
    alerts.push(
      `Freezing (${hour.tempF}°F) — cold weather shortens drone battery life.`,
    );
  }

  return { status, effectiveMph, alerts };
}
