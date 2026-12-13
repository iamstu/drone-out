import { TIME_MS } from "./constants";
import type { HourlyWind } from "./wind";

export type DroneClass = "mini" | "standard";
type WindStatus = "good" | "marginal" | "nofly";

/**
 * Surface-gust thresholds (mph) set below manufacturer max ratings (DJI Mini 4 Pro ~24 mph,
 * Air 3 ~27 mph) because NOAA/NWS reports wind at 33 ft AGL where speeds are typically
 * 20-40% lower than at 200-400 ft flight altitude, and pilots need headwind return margin.
 */
export const DRONE_CLASS_META: Record<
  DroneClass,
  { label: string; subtitle: string; goodMax: number; marginalMax: number }
> = {
  mini: { label: "Mini", subtitle: "<250 g", goodMax: 15, marginalMax: 20 },
  standard: {
    label: "Standard",
    subtitle: "250-900 g",
    goodMax: 18,
    marginalMax: 24,
  },
};

/** Shared accessible symbol + label for each wind status; used by SpotList and WindStrip. */
export const WIND_STATUS_META: Record<
  WindStatus,
  { symbol: string; label: string }
> = {
  good: { symbol: "\u2713", label: "Good wind" },
  marginal: { symbol: "!", label: "Marginal wind" },
  nofly: { symbol: "\u2715", label: "Too windy" },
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
interface HourFlyability {
  status: WindStatus; // Classified from effectiveMph against DRONE_CLASS_META
  effectiveMph: number | null; // gustMph if provided by NWS, else sustained speedMph
  alerts: string[]; // Non-wind advisories (precipitation >=50%, freezing <=32 deg F)
}

const PRECIP_ALERT_MIN_PCT = 50; // Rain/snow risk advisory shown in WindStrip
const FREEZING_TEMP_F = 32; // Consumer LiPo packs lose voltage stability at/below freezing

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
  if (hour.precipPct !== null && hour.precipPct >= PRECIP_ALERT_MIN_PCT) {
    alerts.push(
      `High precipitation chance (${hour.precipPct}%) - avoid flying in rain or snow.`,
    );
  }
  if (hour.tempF !== null && hour.tempF <= FREEZING_TEMP_F) {
    alerts.push(
      `Freezing (${hour.tempF}\u00B0F) - cold weather shortens drone battery life.`,
    );
  }
  return { status, effectiveMph, alerts };
}

/** Calmest daylight flight window found across the next 12h NWS forecast; shown in WindStrip. */
interface BestFlightWindow {
  startMs: number; // Start of recommended window (UTC ms)
  endMs: number; // End of recommended window (UTC ms; +1h or +2h)
  maxGustMph: number; // Peak effective wind (mph) within the window
  status: WindStatus; // Worst wind status inside the window ("good" or "marginal")
  isNow: boolean; // True when the best window starts in the current hour
}

// Recreational drone flights require daylight (or anti-collision lighting); use 7 AM-7 PM local
const DAYLIGHT_START_HOUR = 7;
const DAYLIGHT_END_HOUR = 19;
const MAX_FLYABLE_PRECIP_PCT = 60;

interface FlyableSlot {
  timeMs: number;
  gustMph: number;
  status: WindStatus;
}

interface RankedWindow {
  rank: number;
  window: BestFlightWindow;
}

function toFlyableSlot(
  hour: HourlyWind,
  droneClass: DroneClass,
  getLocalHour: (timestampMs: number) => number,
): FlyableSlot | null {
  const hourEvaluation = evaluateHourFlyability(hour, droneClass);
  const localHour = getLocalHour(hour.timeMs);
  const inDaylight =
    localHour >= DAYLIGHT_START_HOUR && localHour <= DAYLIGHT_END_HOUR;
  const dryEnough =
    hour.precipPct === null || hour.precipPct < MAX_FLYABLE_PRECIP_PCT;
  if (
    !inDaylight ||
    !dryEnough ||
    hourEvaluation.status === "nofly" ||
    hourEvaluation.effectiveMph === null
  ) {
    return null;
  }
  return {
    timeMs: hour.timeMs,
    gustMph: hourEvaluation.effectiveMph,
    status: hourEvaluation.status,
  };
}

function rankSlotSpan(
  slots: FlyableSlot[],
  isNow: boolean,
): RankedWindow | null {
  const first = slots[0];
  const last = slots[slots.length - 1];
  if (!first || !last) return null;
  const gusts = slots.map((slot) => slot.gustMph);
  const status: WindStatus = slots.every((slot) => slot.status === "good")
    ? "good"
    : "marginal";
  const avgGust = gusts.reduce((sum, mph) => sum + mph, 0) / gusts.length;
  return {
    rank: (status === "good" ? 0 : 100) + avgGust,
    window: {
      startMs: first.timeMs,
      endMs: last.timeMs + TIME_MS.hour,
      maxGustMph: Math.max(...gusts),
      status,
      isNow,
    },
  };
}

function pickBestSpan(
  slots: (FlyableSlot | null)[],
  span: number,
): BestFlightWindow | null {
  let best: RankedWindow | null = null;
  for (let startIdx = 0; startIdx <= slots.length - span; startIdx++) {
    const slice = slots
      .slice(startIdx, startIdx + span)
      .filter((slot): slot is FlyableSlot => slot !== null);
    if (slice.length < span) continue;
    const candidate = rankSlotSpan(slice, startIdx === 0);
    if (candidate && (!best || candidate.rank < best.rank)) best = candidate;
  }
  return best?.window ?? null;
}

/**
 * Scan hourly NWS slots for the calmest flyable daylight window (prefers a 2-hour window,
 * falling back to 1 hour if only isolated daylight hours are flyable).
 */
export function findBestFlightWindow(
  hours: HourlyWind[],
  droneClass: DroneClass,
  getLocalHour: (timestampMs: number) => number = (timestampMs) =>
    new Date(timestampMs).getHours(),
): BestFlightWindow | null {
  if (hours.length === 0) return null;
  const slots = hours.map((hour) =>
    toFlyableSlot(hour, droneClass, getLocalHour),
  );
  return pickBestSpan(slots, 2) ?? pickBestSpan(slots, 1);
}
