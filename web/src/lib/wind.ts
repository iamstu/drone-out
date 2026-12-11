import type { NwsGrid } from "../types/spot";

export interface NwsGridValue {
  validTime: string;
  value: number | null;
}

export interface NwsSeries {
  uom?: string;
  values: NwsGridValue[];
}

export interface NwsGridpointResponse {
  properties: {
    windSpeed?: NwsSeries;
    windGust?: NwsSeries;
    windDirection?: NwsSeries;
    temperature?: NwsSeries;
    probabilityOfPrecipitation?: NwsSeries;
  };
}

/** One expanded hourly forecast slot converted from NWS metric series into US units. */
export interface HourlyWind {
  timeMs: number; // Start of hour (UTC ms)
  speedMph: number | null; // Sustained 33 ft surface wind from NWS windSpeed
  gustMph: number | null; // Surface wind gust from NWS windGust (null on calm hours)
  dirDeg: number | null; // Wind bearing in degrees (meteorological "from" direction)
  dirCompass: string | null; // 8-point compass label derived from dirDeg
  tempF: number | null; // Air temp converted from NWS degC; <=32 triggers cold-battery alert
  precipPct: number | null; // Precipitation probability (%); >=50 triggers weather alert
}

/** Parsed & cached 6-hour forecast for a single NWS grid cell. */
export interface GridForecast {
  gridKey: string; // "OFFICE/x,y" (e.g. "BOU/63,100")
  fetchedAtMs: number; // Client timestamp used for 15-minute cache TTL
  hours: HourlyWind[]; // Next 6 hourly slots starting at current floor hour
}

const KMH_TO_MPH = 0.621371;
const KT_TO_MPH = 1.15078;
const MS_TO_MPH = 2.23694;
const CACHE_TTL_MS = 15 * 60 * 1000; // NWS grid forecasts update ~hourly; 15m avoids repeat hits
const FETCH_TIMEOUT_MS = 10_000;
const MAX_CONCURRENCY = 4; // Stay polite to public api.weather.gov rate limits
const STORAGE_PREFIX = "droneout:nws:v2:"; // v2 stores 12h slots for best-window scanning

const COMPASS_8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"] as const;

export function gridKey(grid: NwsGrid): string {
  return `${grid.office}/${grid.x},${grid.y}`;
}

export function kmhToMph(kmh: number): number {
  return kmh * KMH_TO_MPH;
}

export function cToF(celsius: number): number {
  return (celsius * 9) / 5 + 32;
}

export function degToCompass(deg: number): string {
  const norm = ((deg % 360) + 360) % 360;
  const idx = Math.round(norm / 45) % 8;
  return COMPASS_8[idx] ?? "N";
}

/** Parse ISO-8601 duration strings used by NWS (e.g. PT1H, PT11H, P1D, P1DT6H). */
export function parseIsoDurationHours(dur: string): number {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$/.exec(dur.trim());
  if (!match) return 1;
  const days = match[1] ? Number(match[1]) : 0;
  const hours = match[2] ? Number(match[2]) : 0;
  const mins = match[3] ? Number(match[3]) : 0;
  const total = days * 24 + hours + mins / 60;
  return total > 0 ? total : 1;
}

function convertSpeedToMph(val: number, uom?: string): number {
  if (!uom || uom.includes("km_h")) return kmhToMph(val);
  if (uom.includes("kt")) return val * KT_TO_MPH;
  if (uom.includes("m_s")) return val * MS_TO_MPH;
  return val;
}

function convertTempToF(val: number, uom?: string): number {
  if (!uom || uom.includes("degC")) return cToF(val);
  return val;
}

function floorToHourMs(ms: number): number {
  const hourMs = 3_600_000;
  return Math.floor(ms / hourMs) * hourMs;
}

function lookupHourlyValues(
  series: NwsSeries | undefined,
  slotMs: number[],
): (number | null)[] {
  const out: (number | null)[] = slotMs.map(() => null);
  if (!series?.values) return out;

  for (const item of series.values) {
    if (item.value === null || !Number.isFinite(item.value)) continue;
    const [startStr, durStr] = item.validTime.split("/");
    if (!startStr) continue;
    const startMs = Date.parse(startStr);
    if (!Number.isFinite(startMs)) continue;
    const durationMs = parseIsoDurationHours(durStr ?? "PT1H") * 3_600_000;
    const endMs = startMs + durationMs;

    for (let i = 0; i < slotMs.length; i++) {
      const t = slotMs[i]!;
      if (t >= startMs && t < endMs) {
        out[i] = item.value;
      }
    }
  }
  return out;
}

/** Parse a raw NWS `/gridpoints/{office}/{x},{y}` JSON response into hourly slots. */
export function parseNwsGridForecast(
  key: string,
  payload: NwsGridpointResponse,
  nowMs = Date.now(),
  hourCount = 12,
): GridForecast {
  const startMs = floorToHourMs(nowMs);
  const slotMs = Array.from(
    { length: hourCount },
    (_, i) => startMs + i * 3_600_000,
  );
  const props = payload.properties;

  const rawSpeed = lookupHourlyValues(props.windSpeed, slotMs);
  const rawGust = lookupHourlyValues(props.windGust, slotMs);
  const rawDir = lookupHourlyValues(props.windDirection, slotMs);
  const rawTemp = lookupHourlyValues(props.temperature, slotMs);
  const rawPrecip = lookupHourlyValues(props.probabilityOfPrecipitation, slotMs);

  const hours: HourlyWind[] = slotMs.map((timeMs, i) => {
    const sp = rawSpeed[i];
    const gu = rawGust[i];
    const dr = rawDir[i];
    const tp = rawTemp[i];
    const pr = rawPrecip[i];

    return {
      timeMs,
      speedMph:
        sp !== null && sp !== undefined
          ? Math.round(convertSpeedToMph(sp, props.windSpeed?.uom))
          : null,
      gustMph:
        gu !== null && gu !== undefined
          ? Math.round(convertSpeedToMph(gu, props.windGust?.uom))
          : null,
      dirDeg: dr !== null && dr !== undefined ? Math.round(dr) : null,
      dirCompass: dr !== null && dr !== undefined ? degToCompass(dr) : null,
      tempF:
        tp !== null && tp !== undefined
          ? Math.round(convertTempToF(tp, props.temperature?.uom))
          : null,
      precipPct: pr !== null && pr !== undefined ? Math.round(pr) : null,
    };
  });

  return {
    gridKey: key,
    fetchedAtMs: nowMs,
    hours,
  };
}

// --- Client cache + concurrency-limited fetcher ---

const memoryCache = new Map<string, GridForecast>();
const inflight = new Map<string, Promise<GridForecast>>();
let activeRequests = 0;
const queue: (() => void)[] = [];

function readCached(key: string, nowMs = Date.now()): GridForecast | null {
  const mem = memoryCache.get(key);
  if (mem && nowMs - mem.fetchedAtMs < CACHE_TTL_MS) {
    return mem;
  }
  if (typeof sessionStorage !== "undefined") {
    try {
      const raw = sessionStorage.getItem(STORAGE_PREFIX + key);
      if (raw) {
        const parsed = JSON.parse(raw) as GridForecast;
        if (nowMs - parsed.fetchedAtMs < CACHE_TTL_MS) {
          memoryCache.set(key, parsed);
          return parsed;
        }
      }
    } catch {
      // Ignore storage quota or private-mode errors
    }
  }
  return null;
}

function writeCached(forecast: GridForecast): void {
  memoryCache.set(forecast.gridKey, forecast);
  if (typeof sessionStorage !== "undefined") {
    try {
      sessionStorage.setItem(
        STORAGE_PREFIX + forecast.gridKey,
        JSON.stringify(forecast),
      );
    } catch {
      // Ignore storage errors
    }
  }
}

async function runWithLimit<T>(task: () => Promise<T>): Promise<T> {
  if (activeRequests >= MAX_CONCURRENCY) {
    await new Promise<void>((resolve) => queue.push(resolve));
  }
  activeRequests += 1;
  try {
    return await task();
  } finally {
    activeRequests -= 1;
    const next = queue.shift();
    if (next) next();
  }
}

export function getCachedGridForecast(grid: NwsGrid): GridForecast | null {
  return readCached(gridKey(grid));
}

export async function fetchGridForecast(grid: NwsGrid): Promise<GridForecast> {
  const key = gridKey(grid);
  const cached = readCached(key);
  if (cached) return cached;

  const existing = inflight.get(key);
  if (existing) return existing;

  const promise = runWithLimit(async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
    try {
      const url = `https://api.weather.gov/gridpoints/${grid.office}/${grid.x},${grid.y}`;
      const resp = await fetch(url, {
        headers: { Accept: "application/geo+json" },
        signal: controller.signal,
      });
      if (!resp.ok) {
        throw new Error(`NWS API returned ${resp.status}`);
      }
      const data = (await resp.json()) as NwsGridpointResponse;
      const parsed = parseNwsGridForecast(key, data);
      writeCached(parsed);
      return parsed;
    } finally {
      clearTimeout(timer);
    }
  }).finally(() => {
    inflight.delete(key);
  });

  inflight.set(key, promise);
  return promise;
}
