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

/** Calmest daylight flight window found across the next 12h NWS forecast; shown in WindStrip. */
export interface BestFlightWindow {
  startMs: number; // Start of recommended window (UTC ms)
  endMs: number; // End of recommended window (UTC ms; +1h or +2h)
  maxGustMph: number; // Peak effective wind (mph) within the window
  status: WindStatus; // Worst wind status inside the window ("good" or "marginal")
  isNow: boolean; // True when the best window starts in the current hour
}

// Recreational drone flights require daylight (or anti-collision lighting); use 7 AM–7 PM local
const DAYLIGHT_START_HOUR = 7;
const DAYLIGHT_END_HOUR = 19;
const MAX_FLYABLE_PRECIP_PCT = 60;

/**
 * Scan hourly NWS slots for the calmest flyable daylight window (prefers a 2-hour window,
 * falling back to 1 hour if only isolated daylight hours are flyable).
 */
export function findBestFlightWindow(
  hours: HourlyWind[],
  droneClass: DroneClass,
  getLocalHour: (ms: number) => number = (ms) => new Date(ms).getHours(),
): BestFlightWindow | null {
  if (hours.length === 0) return null;

  const evaluated = hours.map((h, idx) => {
    const ev = evaluateHourFlyability(h, droneClass);
    const localHr = getLocalHour(h.timeMs);
    const daylight =
      localHr >= DAYLIGHT_START_HOUR && localHr <= DAYLIGHT_END_HOUR;
    const dryEnough =
      h.precipPct === null || h.precipPct < MAX_FLYABLE_PRECIP_PCT;
    const flyable =
      daylight &&
      dryEnough &&
      ev.status !== "nofly" &&
      ev.effectiveMph !== null;
    return { h, ev, idx, flyable };
  });

  // Prefer consecutive 2-hour windows, ranked by status (good > marginal) then lowest avg gust
  let bestPair: { score: number; window: BestFlightWindow } | null = null;
  for (let i = 0; i < evaluated.length - 1; i++) {
    const a = evaluated[i]!;
    const b = evaluated[i + 1]!;
    if (!a.flyable || !b.flyable) continue;
    const maxGust = Math.max(a.ev.effectiveMph!, b.ev.effectiveMph!);
    const avgGust = (a.ev.effectiveMph! + b.ev.effectiveMph!) / 2;
    const status: WindStatus =
      a.ev.status === "good" && b.ev.status === "good" ? "good" : "marginal";
    const rankScore = (status === "good" ? 0 : 100) + avgGust;
    if (!bestPair || rankScore < bestPair.score) {
      bestPair = {
        score: rankScore,
        window: {
          startMs: a.h.timeMs,
          endMs: b.h.timeMs + 3_600_000,
          maxGustMph: maxGust,
          status,
          isNow: i === 0,
        },
      };
    }
  }
  if (bestPair) return bestPair.window;

  // Fallback: calmest single flyable daylight hour
  let bestSingle: { score: number; window: BestFlightWindow } | null = null;
  for (const item of evaluated) {
    if (!item.flyable) continue;
    const rankScore =
      (item.ev.status === "good" ? 0 : 100) + item.ev.effectiveMph!;
    if (!bestSingle || rankScore < bestSingle.score) {
      bestSingle = {
        score: rankScore,
        window: {
          startMs: item.h.timeMs,
          endMs: item.h.timeMs + 3_600_000,
          maxGustMph: item.ev.effectiveMph!,
          status: item.ev.status,
          isNow: item.idx === 0,
        },
      };
    }
  }
  return bestSingle?.window ?? null;
}
