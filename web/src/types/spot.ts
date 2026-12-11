/* Generated from pipeline/droneout/schema.py — do not edit manually. */

export type Type = "FeatureCollection";
export type Type1 = "Feature";
export type Type2 = "Point";
/**
 * @minItems 2
 * @maxItems 2
 */
export type Coordinates = [unknown, unknown];
export type Id = string;
export type Name = string;
export type Kind = "park" | "club_field";
export type Tier = "great" | "ok" | "poor" | "nofly";
export type Score = number | null;
export type Open = number;
export type Trees = number;
export type Power = number;
export type Buildings = number;
export type People = number;
export type Airspace = number;
export type Slope = number;
export type Surface = number;
export type Kind1 = "good" | "warn" | "bad";
export type Text = string;
export type Reasons = Reason[];
export type Warnings = string[];
export type Clearradiusm = number;
export type Maxbldgh100M = number;
export type Bldghestimated = boolean;
export type Ntrees50M = number;
export type Distpowerlinem = number | null;
export type Disttowerm = number | null;
export type Surface1 = string;
export type Faaceilingft = number | null;
export type Laancrequired = boolean;
export type Stadiumeventnm = number | null;
export type Slopedeg = number;
export type Slopep90Deg = number;
export type Elevm = number;
export type Toilet = number | null;
export type Water = number | null;
export type Parking = number | null;
export type Office = string;
export type X = number;
export type Y = number;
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
  nwsGrid: NwsGrid;
  sourceIds: Sourceids;
}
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
export interface Amenities {
  toilet?: Toilet;
  water?: Water;
  parking?: Parking;
}
export interface NwsGrid {
  office: Office;
  x: X;
  y: Y;
}
