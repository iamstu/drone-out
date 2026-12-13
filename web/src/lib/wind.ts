import type { NwsGrid } from "../types/spot";
import { TIME_MS, URLS } from "./constants";

interface NwsGridValue {
  validTime: string;
  value: number | null;
}

interface NwsSeries {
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

/** Parsed & cached forecast for a single NWS grid cell. */
export interface GridForecast {
  gridKey: string; // "OFFICE/x,y" (e.g. "BOU/63,100")
  fetchedAtMs: number; // Client timestamp used for 15-minute cache TTL
  hours: HourlyWind[]; // Next 12 hourly slots starting at current floor hour
}

const KMH_TO_MPH = 0.621371;
const KT_TO_MPH = 1.15078;
const MS_TO_MPH = 2.23694;
const CACHE_TTL_MS = 15 * 60 * 1000; // NWS grid forecasts update ~hourly; 15m avoids repeat hits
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

export function degToCompass(degrees: number): string {
  const normalizedDegrees = ((degrees % 360) + 360) % 360;
  return COMPASS_8[Math.round(normalizedDegrees / 45) % 8] ?? "N";
}

/** Parse ISO-8601 duration strings used by NWS (e.g. PT1H, PT11H, P1D, P1DT6H). */
export function parseIsoDurationHours(duration: string): number {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$/.exec(
    duration.trim(),
  );
  if (!match) return 1;
  const total =
    Number(match[1] ?? 0) * 24 +
    Number(match[2] ?? 0) +
    Number(match[3] ?? 0) / 60;
  return total > 0 ? total : 1;
}

function convertSpeedToMph(value: number, unitOfMeasure?: string): number {
  if (!unitOfMeasure || unitOfMeasure.includes("km_h")) return kmhToMph(value);
  if (unitOfMeasure.includes("kt")) return value * KT_TO_MPH;
  if (unitOfMeasure.includes("m_s")) return value * MS_TO_MPH;
  return value;
}

function convertTempToF(value: number, unitOfMeasure?: string): number {
  return !unitOfMeasure || unitOfMeasure.includes("degC") ? cToF(value) : value;
}

function parseValidWindow(validTime: string): [number, number] | null {
  const [startText, durationText] = validTime.split("/");
  const startMs = startText ? Date.parse(startText) : NaN;
  if (!Number.isFinite(startMs)) return null;
  return [
    startMs,
    startMs + parseIsoDurationHours(durationText ?? "PT1H") * TIME_MS.hour,
  ];
}

function applyWindowToSlots(
  values: (number | null)[],
  slotMs: number[],
  range: [number, number],
  metricValue: number,
): void {
  for (let slotIndex = 0; slotIndex < slotMs.length; slotIndex++) {
    const slotTime = slotMs[slotIndex];
    if (slotTime !== undefined && slotTime >= range[0] && slotTime < range[1]) {
      values[slotIndex] = metricValue;
    }
  }
}

function lookupHourlyValues(
  series: NwsSeries | undefined,
  slotMs: number[],
): (number | null)[] {
  const values: (number | null)[] = slotMs.map(() => null);
  for (const item of series?.values ?? []) {
    if (item.value === null || !Number.isFinite(item.value)) continue;
    const windowRange = parseValidWindow(item.validTime);
    if (windowRange)
      applyWindowToSlots(values, slotMs, windowRange, item.value);
  }
  return values;
}

function mapOptionalNumber<T>(
  value: number | null | undefined,
  transform: (numericValue: number) => T,
): T | null {
  return value === null || value === undefined ? null : transform(value);
}

/** Parse a raw NWS `/gridpoints/{office}/{x},{y}` JSON response into hourly slots. */
export function parseNwsGridForecast(
  payload: NwsGridpointResponse,
  nowMs = Date.now(),
  hourCount = 12,
): HourlyWind[] {
  const startMs = Math.floor(nowMs / TIME_MS.hour) * TIME_MS.hour;
  const slotMs = Array.from(
    { length: hourCount },
    (_, offset) => startMs + offset * TIME_MS.hour,
  );
  const props = payload.properties;
  const speedSeries = lookupHourlyValues(props.windSpeed, slotMs);
  const gustSeries = lookupHourlyValues(props.windGust, slotMs);
  const dirSeries = lookupHourlyValues(props.windDirection, slotMs);
  const tempSeries = lookupHourlyValues(props.temperature, slotMs);
  const precipSeries = lookupHourlyValues(
    props.probabilityOfPrecipitation,
    slotMs,
  );

  return slotMs.map((timeMs, slotIndex) => ({
    timeMs,
    speedMph: mapOptionalNumber(speedSeries[slotIndex], (rawSpeed) =>
      Math.round(convertSpeedToMph(rawSpeed, props.windSpeed?.uom)),
    ),
    gustMph: mapOptionalNumber(gustSeries[slotIndex], (rawGust) =>
      Math.round(convertSpeedToMph(rawGust, props.windGust?.uom)),
    ),
    dirDeg: mapOptionalNumber(dirSeries[slotIndex], Math.round),
    dirCompass: mapOptionalNumber(dirSeries[slotIndex], degToCompass),
    tempF: mapOptionalNumber(tempSeries[slotIndex], (rawTemp) =>
      Math.round(convertTempToF(rawTemp, props.temperature?.uom)),
    ),
    precipPct: mapOptionalNumber(precipSeries[slotIndex], Math.round),
  }));
}

function isFresh(
  forecast: GridForecast | undefined,
  nowMs: number,
): forecast is GridForecast {
  return Boolean(forecast && nowMs - forecast.fetchedAtMs < CACHE_TTL_MS);
}

function isGridForecast(value: unknown): value is GridForecast {
  if (typeof value !== "object" || value === null) return false;
  return (
    "gridKey" in value &&
    typeof value.gridKey === "string" &&
    "fetchedAtMs" in value &&
    typeof value.fetchedAtMs === "number" &&
    "hours" in value &&
    Array.isArray(value.hours)
  );
}

function readSessionCache(key: string, nowMs: number): GridForecast | null {
  if (typeof sessionStorage === "undefined") return null;
  try {
    const cachedJson = sessionStorage.getItem(STORAGE_PREFIX + key);
    if (!cachedJson) return null;
    const parsed: unknown = JSON.parse(cachedJson);
    return isGridForecast(parsed) && isFresh(parsed, nowMs) ? parsed : null;
  } catch {
    return null;
  }
}

function writeSessionCache(forecast: GridForecast): void {
  if (typeof sessionStorage === "undefined") return;
  try {
    sessionStorage.setItem(
      STORAGE_PREFIX + forecast.gridKey,
      JSON.stringify(forecast),
    );
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

async function fetchNwsGridJson(grid: NwsGrid): Promise<NwsGridpointResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIME_MS.fetchTimeout);
  const url = `${URLS.nwsApiBase}/gridpoints/${grid.office}/${grid.x},${grid.y}`;
  try {
    const response = await fetch(url, {
      headers: { Accept: "application/geo+json" },
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`NWS API returned ${response.status}`);
    return (await response.json()) as NwsGridpointResponse;
  } finally {
    clearTimeout(timer);
  }
}

interface WindClient {
  getCached: (grid: NwsGrid) => GridForecast | null;
  fetchForecast: (grid: NwsGrid) => Promise<GridForecast>;
}

/** Create an isolated NWS wind client with its own cache and concurrency limiter. */
function createWindClient(): WindClient {
  const memoryCache = new Map<string, GridForecast>();
  const inflight = new Map<string, Promise<GridForecast>>();
  let activeRequests = 0;
  const waiting: (() => void)[] = [];

  async function runLimited<T>(task: () => Promise<T>): Promise<T> {
    if (activeRequests >= MAX_CONCURRENCY) {
      await new Promise<void>((resolve) => waiting.push(resolve));
    }
    activeRequests += 1;
    try {
      return await task();
    } finally {
      activeRequests -= 1;
      waiting.shift()?.();
    }
  }

  function readCached(key: string): GridForecast | null {
    const nowMs = Date.now();
    const memoryHit = memoryCache.get(key);
    if (isFresh(memoryHit, nowMs)) return memoryHit;
    const stored = readSessionCache(key, nowMs);
    if (stored) memoryCache.set(key, stored);
    return stored;
  }

  function fetchForecast(grid: NwsGrid): Promise<GridForecast> {
    const key = gridKey(grid);
    const cached = readCached(key);
    if (cached) return Promise.resolve(cached);
    const existing = inflight.get(key);
    if (existing) return existing;

    const promise = runLimited(async () => {
      const nowMs = Date.now();
      const hours = parseNwsGridForecast(await fetchNwsGridJson(grid), nowMs);
      const forecast: GridForecast = {
        gridKey: key,
        fetchedAtMs: nowMs,
        hours,
      };
      memoryCache.set(key, forecast);
      writeSessionCache(forecast);
      return forecast;
    }).finally(() => inflight.delete(key));

    inflight.set(key, promise);
    return promise;
  }

  return {
    getCached: (grid) => readCached(gridKey(grid)),
    fetchForecast,
  };
}

const defaultWindClient = createWindClient();

export function getCachedGridForecast(grid: NwsGrid): GridForecast | null {
  return defaultWindClient.getCached(grid);
}

export function fetchGridForecast(grid: NwsGrid): Promise<GridForecast> {
  return defaultWindClient.fetchForecast(grid);
}
