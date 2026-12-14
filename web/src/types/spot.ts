/* Generated from pipeline/droneout/schema.py - do not edit manually. */

export type Type = "FeatureCollection";
export type Type1 = "Feature";
export type Type2 = "Point";
/**
 * Launch point [lon, lat] in WGS84.
 *
 * @minItems 2
 * @maxItems 2
 */
export type Coordinates = [number, number];
/**
 * Deterministic hash of parent Overture IDs, launch index, and XY.
 */
export type Id = string;
/**
 * Park/area name from Overture land_use, nearby Places, or nearest road.
 */
export type Name = string;
/**
 * 'park' from Overture open space or 'club_field' from FAA fixed sites.
 */
export type Kind = "park" | "club_field";
/**
 * Rating tier driving map marker color, icon, and filter pills.
 */
export type Tier = "great" | "ok" | "poor" | "nofly";
/**
 * Weighted 0-100 suitability score; null when nofly.
 */
export type Score = number | null;
/**
 * Clear launch radius scaled over 12-65 m.
 */
export type Open = number;
/**
 * Tree clearance within 50 m (0 at >=25 mapped trees).
 */
export type Trees = number;
/**
 * Worst of power-line (25-150 m) and tower (10-80 m) clearance.
 */
export type Power = number;
/**
 * Tallest building within 100 m scaled over 8-30 m.
 */
export type Buildings = number;
/**
 * Setback from sensitive land use: 1.0 none, 0.5 residential, 0.2 school/hospital.
 */
export type People = number;
/**
 * FAA ceiling score: 1.0 uncontrolled, 0.9 at 400 ft, 0.6 at 200 ft, 0.3 at 100 ft.
 */
export type Airspace = number;
/**
 * 90th-percentile launch slope scaled over 2-10 deg.
 */
export type Slope = number;
/**
 * Ground surface quality: 1.0 grass/dirt, 0.8 unknown, 0.7 paved, 0.5 sand/gravel.
 */
export type Surface = number;
/**
 * Severity badge shown in SpotSheet (good, warn, or bad).
 */
export type Kind1 = "good" | "warn" | "bad";
/**
 * Plain-language explanation generated offline by droneout.reasons.
 */
export type Text = string;
/**
 * Up to 6 ordered reasons shown directly in the SpotSheet UI.
 */
export type Reasons = Reason[];
/**
 * Non-disqualifying cautions (LAANC, stadium events, helipad, data gaps).
 */
export type Warnings = string[];
/**
 * Radius (m) of largest obstacle-free circle from shapely.maximum_inscribed_circle.
 */
export type Clearradiusm = number;
/**
 * Tallest Overture building within 100 m of launch point (meters).
 */
export type Maxbldgh100M = number;
/**
 * True if maxBldgH100m was estimated from floor count or footprint area.
 */
export type Bldghestimated = boolean;
/**
 * Mapped Overture tree points/wood equivalents within 50 m.
 */
export type Ntrees50M = number;
/**
 * Meters to nearest power line (null if >500 m).
 */
export type Distpowerlinem = number | null;
/**
 * Meters to nearest power/comm tower (null if >500 m).
 */
export type Disttowerm = number | null;
/**
 * Surface from Overture land_use.surface, inferred from class, or 'unknown'.
 */
export type Surface1 = string;
/**
 * FAA UAS Facility Map ceiling (ft); null = uncontrolled Class G (400 ft).
 */
export type Faaceilingft = number | null;
/**
 * True when inside controlled FAA grid requiring LAANC authorization.
 */
export type Laancrequired = boolean;
/**
 * Distance (NM) to nearest FAA stadium if <=3.5 NM (3 NM TFR + 0.5 NM VLOS).
 */
export type Stadiumeventnm = number | null;
/**
 * Terrain slope (deg) at launch point from USGS 3DEP 10 m DEM.
 */
export type Slopedeg = number;
/**
 * 90th-percentile slope (deg) across the clear circle; >10 deg is hard-no.
 */
export type Slopep90Deg = number;
/**
 * Ground elevation (m) at launch point from USGS 3DEP DEM.
 */
export type Elevm = number;
/**
 * Meters to nearest mapped public toilet.
 */
export type Toilet = number | null;
/**
 * Meters to nearest drinking water fountain.
 */
export type Water = number | null;
/**
 * Meters to nearest mapped parking area.
 */
export type Parking = number | null;
/**
 * Place primary name from Overture Places.
 */
export type Name1 = string;
/**
 * Human-readable category label (e.g. Coffee shop, Brewery).
 */
export type Category = string;
/**
 * Straight-line distance from launch point in meters.
 */
export type Distancem = number;
/**
 * Up to 3 nearest open cafes, restaurants, breweries, or hobby shops <=600 m.
 */
export type Nearbyplaces = NearbyPlace[];
/**
 * NWS Weather Forecast Office code (e.g. BOU for Boulder/FoCo).
 */
export type Office = string;
/**
 * NWS forecast grid X index.
 */
export type X = number;
/**
 * NWS forecast grid Y index.
 */
export type Y = number;
/**
 * Parent Overture GERS IDs (or FAA site key) for lineage.
 */
export type Sourceids = string[];
export type Features = SpotFeature[];

export interface SpotFeatureCollection {
  type?: Type;
  features: Features;
}
export interface SpotFeature {
  type?: Type1;
  geometry: PointGeometry;
  properties: SpotProps;
}
export interface PointGeometry {
  type?: Type2;
  coordinates: Coordinates;
}
/**
 * Pre-computed launch spot properties exported to web/public/data/<city>/spots.geojson.
 */
export interface SpotProps {
  id: Id;
  name: Name;
  kind: Kind;
  tier: Tier;
  score?: Score;
  subscores: Subscores;
  reasons: Reasons;
  warnings: Warnings;
  clearRadiusM: Clearradiusm;
  maxBldgH100m: Maxbldgh100M;
  bldgHEstimated: Bldghestimated;
  nTrees50m: Ntrees50M;
  distPowerLineM?: Distpowerlinem;
  distTowerM?: Disttowerm;
  surface: Surface1;
  faaCeilingFt?: Faaceilingft;
  laancRequired: Laancrequired;
  stadiumEventNm?: Stadiumeventnm;
  slopeDeg: Slopedeg;
  slopeP90Deg: Slopep90Deg;
  elevM: Elevm;
  amenities: Amenities;
  nearbyPlaces?: Nearbyplaces;
  nwsGrid: NwsGrid;
  sourceIds: Sourceids;
}
/**
 * Per-factor 0-1 breakdown from droneout.score.
 */
export interface Subscores {
  open: Open;
  trees: Trees;
  power: Power;
  buildings: Buildings;
  people: People;
  airspace: Airspace;
  slope: Slope;
  surface: Surface;
}
export interface Reason {
  kind: Kind1;
  text: Text;
}
/**
 * Nearest mapped restroom, water, and parking distances.
 */
export interface Amenities {
  toilet?: Toilet;
  water?: Water;
  parking?: Parking;
}
/**
 * High-confidence open Overture Place within 600 m for post-flight stops.
 */
export interface NearbyPlace {
  name: Name1;
  category: Category;
  distanceM: Distancem;
}
/**
 * NWS forecast grid cell used for live browser wind fetches.
 */
export interface NwsGrid {
  office: Office;
  x: X;
  y: Y;
}
