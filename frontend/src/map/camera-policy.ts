/**
 * Camera policy - the single source of truth for how the map moves.
 *
 * The server decides WHERE the camera may go (it derives every target from
 * PostGIS geometry). This module decides HOW it gets there: zoom level,
 * padding around the chat panel, animation duration, and whether to move at
 * all. No `flyTo` call exists anywhere else in the app (spec 4.5).
 */

import type { LngLatBoundsLike, Map as MapLibreMap, PaddingOptions } from "maplibre-gl";

import type { CameraTarget } from "@/features/shared/schemas";

/* -------------------------------------------------------------------------- */
/* tuning                                                                      */
/* -------------------------------------------------------------------------- */

/**
 * Target zoom when flying to a single point, by entity type.
 *
 * A mountain pass deserves a closer look than an island group; using one zoom
 * for everything is what makes map assistants feel wrong.
 */
const POINT_ZOOM: Record<string, number> = {
  pass: 11,
  peak: 10.5,
  mountain: 10,
  dam: 12,
  waterfall: 12,
  city: 10,
  settlement: 11,
  place: 11,
  island: 8,
  glacier: 10,
  lake: 9.5,
  river_basin: 6,
  state: 6,
  union_territory: 6.5,
  country: 4,
  continent: 2.5,
  ocean: 2.5,
  sea: 4,
};
const DEFAULT_POINT_ZOOM = 9;

/** Base breathing room, in CSS pixels, around a fitted feature. */
const BASE_PADDING = 56;

const MIN_DURATION_MS = 450;
const MAX_DURATION_MS = 1600;

/**
 * How much of the viewport a feature must already occupy for us to consider it
 * "comfortably visible" and skip the move (spec 4.5: avoid pointless camera
 * movement).
 */
const ALREADY_VISIBLE_MIN_COVERAGE = 0.18;
const ALREADY_VISIBLE_MAX_COVERAGE = 0.92;

/* -------------------------------------------------------------------------- */
/* types                                                                       */
/* -------------------------------------------------------------------------- */

/** Space occupied by UI chrome, so the feature is centred in the VISIBLE map. */
export interface PanelInsets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export const NO_INSETS: PanelInsets = { top: 0, right: 0, bottom: 0, left: 0 };

export type CameraMove =
  | {
      kind: "flyTo";
      center: [number, number];
      zoom: number;
      duration: number;
      padding: PaddingOptions;
    }
  | {
      kind: "fitBounds";
      bounds: LngLatBoundsLike;
      maxZoom: number;
      duration: number;
      padding: PaddingOptions;
    }
  | { kind: "none"; reason: string };

export interface CameraOptions {
  entityType?: string;
  insets?: PanelInsets;
  reducedMotion?: boolean;
  /** Set when the user explicitly asked to refocus; skips the visibility check. */
  force?: boolean;
  maxZoom?: number;
}

/* -------------------------------------------------------------------------- */
/* helpers                                                                     */
/* -------------------------------------------------------------------------- */

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function paddingFor(insets: PanelInsets): PaddingOptions {
  return {
    top: BASE_PADDING + insets.top,
    right: BASE_PADDING + insets.right,
    bottom: BASE_PADDING + insets.bottom,
    left: BASE_PADDING + insets.left,
  };
}

export function pointZoomFor(entityType: string | undefined): number {
  if (!entityType) return DEFAULT_POINT_ZOOM;
  return POINT_ZOOM[entityType] ?? DEFAULT_POINT_ZOOM;
}

/**
 * Convert a target's bounds into something MapLibre can fit.
 *
 * A feature crossing the antimeridian arrives with west > east. Fitting that
 * naively spans the whole globe, so we unwrap by adding 360 degrees to the
 * eastern edge - MapLibre handles longitudes beyond 180 correctly (spec 4.5).
 */
export function normaliseBounds(
  bounds: [number, number, number, number],
  crossesAntimeridian: boolean,
): LngLatBoundsLike {
  let [west, south, east, north] = bounds;
  if (crossesAntimeridian || west > east) {
    east += 360;
  }
  // Guard against a degenerate box, which MapLibre rejects.
  if (Math.abs(east - west) < 1e-6) {
    west -= 1e-4;
    east += 1e-4;
  }
  if (Math.abs(north - south) < 1e-6) {
    south -= 1e-4;
    north += 1e-4;
  }
  return [
    [west, south],
    [east, north],
  ];
}

/** Rough angular distance in degrees, good enough to scale a duration. */
function degreeDistance(a: [number, number], b: [number, number]): number {
  const dLng = Math.abs(a[0] - b[0]);
  const wrapped = Math.min(dLng, 360 - dLng);
  const dLat = Math.abs(a[1] - b[1]);
  return Math.sqrt(wrapped * wrapped + dLat * dLat);
}

function durationFor(
  map: MapLibreMap,
  target: [number, number],
  reducedMotion: boolean,
): number {
  if (reducedMotion) return 0;
  const current = map.getCenter();
  const distance = degreeDistance([current.lng, current.lat], target);
  // Short hops stay snappy; cross-continent jumps get a little more time so
  // they read as movement rather than a cut.
  const scaled = MIN_DURATION_MS + distance * 14;
  return Math.round(Math.min(MAX_DURATION_MS, Math.max(MIN_DURATION_MS, scaled)));
}

/**
 * Is the target already comfortably framed?
 *
 * Returns true only when the feature is fully inside the visible map area AND
 * occupies a sensible share of it - so we skip a jarring re-centre when the
 * student asks about something already on screen, but still zoom in when the
 * feature is a speck.
 */
function isAlreadyWellFramed(
  map: MapLibreMap,
  target: CameraTarget,
  insets: PanelInsets,
): boolean {
  if (target.crosses_antimeridian) return false;

  const canvas = map.getCanvas();
  const visibleWidth = canvas.clientWidth - insets.left - insets.right;
  const visibleHeight = canvas.clientHeight - insets.top - insets.bottom;
  if (visibleWidth <= 0 || visibleHeight <= 0) return false;

  const bounds = target.bounds;
  const corners: Array<[number, number]> = bounds
    ? [
        [bounds[0], bounds[1]],
        [bounds[2], bounds[3]],
      ]
    : [target.center, target.center];

  const projected = corners.map((c) => map.project(c));
  const minX = Math.min(...projected.map((p) => p.x));
  const maxX = Math.max(...projected.map((p) => p.x));
  const minY = Math.min(...projected.map((p) => p.y));
  const maxY = Math.max(...projected.map((p) => p.y));

  const insideVisibleArea =
    minX >= insets.left &&
    maxX <= canvas.clientWidth - insets.right &&
    minY >= insets.top &&
    maxY <= canvas.clientHeight - insets.bottom;

  if (!insideVisibleArea) return false;
  if (!bounds) {
    // A point already on screen is "framed" only if we are reasonably zoomed.
    return map.getZoom() >= DEFAULT_POINT_ZOOM - 2;
  }

  const coverage = Math.max(
    (maxX - minX) / visibleWidth,
    (maxY - minY) / visibleHeight,
  );
  return coverage >= ALREADY_VISIBLE_MIN_COVERAGE && coverage <= ALREADY_VISIBLE_MAX_COVERAGE;
}

/* -------------------------------------------------------------------------- */
/* policy                                                                      */
/* -------------------------------------------------------------------------- */

/** Decide the camera move for a single server-derived target. */
export function planMove(
  map: MapLibreMap,
  target: CameraTarget,
  options: CameraOptions = {},
): CameraMove {
  const insets = options.insets ?? NO_INSETS;
  const reducedMotion = options.reducedMotion ?? prefersReducedMotion();
  const padding = paddingFor(insets);

  if (!options.force && isAlreadyWellFramed(map, target, insets)) {
    return { kind: "none", reason: "already_visible" };
  }

  if (target.kind === "bounds" && target.bounds) {
    return {
      kind: "fitBounds",
      bounds: normaliseBounds(target.bounds, target.crosses_antimeridian),
      maxZoom: options.maxZoom ?? 12,
      duration: durationFor(map, target.center, reducedMotion),
      padding,
    };
  }

  return {
    kind: "flyTo",
    center: target.center,
    zoom: Math.min(options.maxZoom ?? 24, pointZoomFor(options.entityType)),
    duration: durationFor(map, target.center, reducedMotion),
    padding,
  };
}

/**
 * Union several targets into one fit.
 *
 * Returns null when any member crosses the antimeridian, because a naive union
 * would then span the globe. The caller falls back to focusing one entity
 * rather than zooming out to the whole world (spec 4.5).
 */
export function unionTargets(targets: CameraTarget[]): CameraTarget | null {
  const usable = targets.filter(Boolean);
  if (usable.length === 0) return null;
  if (usable.length === 1) return usable[0];
  if (usable.some((t) => t.crosses_antimeridian)) return null;

  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;

  for (const target of usable) {
    const [w, s, e, n] = target.bounds ?? [
      target.center[0],
      target.center[1],
      target.center[0],
      target.center[1],
    ];
    west = Math.min(west, w);
    south = Math.min(south, s);
    east = Math.max(east, e);
    north = Math.max(north, n);
  }

  if (!Number.isFinite(west) || west > east || south > north) return null;

  return {
    kind: "bounds",
    center: [(west + east) / 2, (south + north) / 2],
    bounds: [west, south, east, north],
    crosses_antimeridian: false,
  };
}
