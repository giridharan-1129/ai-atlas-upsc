/**
 * MapLibre style construction for the atlas overlay.
 *
 * Design decision: ONE GeoJSON source and seven style layers, with colour
 * driven by the `group` property, rather than one layer per category. Toggling
 * a category is then a filter update instead of adding and removing layers,
 * and the layer count stays constant as the catalogue grows (spec 6.3, 10.2).
 *
 * Two kinds of state, deliberately kept apart:
 *   - `__emphasis` lives in feature PROPERTIES, because MapLibre filters
 *     cannot read feature-state, and the related/primary distinction needs a
 *     filter (dashed lines are not data-driven).
 *   - `selected` / `hovered` live in FEATURE-STATE, because they change on
 *     every pointer move and must never trigger a source rebuild.
 */

import type {
  CircleLayerSpecification,
  DataDrivenPropertyValueSpecification,
  ExpressionSpecification,
  FillLayerSpecification,
  FilterSpecification,
  LineLayerSpecification,
  SymbolLayerSpecification,
} from "maplibre-gl";

import type { LayerConfig } from "@/features/shared/schemas";

export const ATLAS_SOURCE_ID = "atlas";

export const LAYER_IDS = {
  fill: "atlas-fill",
  fillOutline: "atlas-fill-outline",
  lineCasing: "atlas-line-casing",
  lineRelated: "atlas-line-related",
  line: "atlas-line",
  circleHalo: "atlas-circle-halo",
  circle: "atlas-circle",
  label: "atlas-label",
} as const;

/** Every layer this module owns, bottom to top. Used for cleanup and ordering. */
export const ALL_LAYER_IDS: string[] = Object.values(LAYER_IDS);

const FALLBACK_COLOR = "#78716c";

/* -------------------------------------------------------------------------- */
/* expressions                                                                 */
/* -------------------------------------------------------------------------- */

/**
 * `match` on the group property → the registry colour.
 * Built from server config so colours stay versioned with the data.
 */
export function colorExpression(
  layers: LayerConfig[],
): DataDrivenPropertyValueSpecification<string> {
  const pairs: (string | string[])[] = [];
  for (const layer of layers) {
    pairs.push(layer.id, layer.color);
  }
  if (pairs.length === 0) return FALLBACK_COLOR;
  return [
    "match",
    ["get", "group"],
    ...pairs,
    FALLBACK_COLOR,
  ] as unknown as DataDrivenPropertyValueSpecification<string>;
}

/** Only render features whose category group is currently switched on. */
export function visibilityFilter(visibleGroups: string[]): FilterSpecification {
  if (visibleGroups.length === 0) {
    // An explicit never-match beats hiding the layer: it keeps layer ids
    // stable so feature-state and event handlers survive a full toggle-off.
    return ["==", ["literal", 1], ["literal", 0]] as FilterSpecification;
  }
  return [
    "in",
    ["get", "group"],
    ["literal", visibleGroups],
  ] as unknown as FilterSpecification;
}

function and(...filters: FilterSpecification[]): FilterSpecification {
  return ["all", ...filters] as unknown as FilterSpecification;
}

const IS_POLYGON = ["==", ["get", "geometry_kind"], "polygon"] as unknown as FilterSpecification;
const IS_LINE = ["==", ["get", "geometry_kind"], "line"] as unknown as FilterSpecification;
const IS_POINT = ["==", ["get", "geometry_kind"], "point"] as unknown as FilterSpecification;
const IS_RELATED = ["==", ["get", "__emphasis"], "secondary"] as unknown as FilterSpecification;
const NOT_RELATED = ["!=", ["get", "__emphasis"], "secondary"] as unknown as FilterSpecification;
const IS_FOCUSED = [
  "in",
  ["get", "__emphasis"],
  ["literal", ["primary", "secondary"]],
] as unknown as FilterSpecification;

/** True when the feature is selected or AI-highlighted as primary. */
const IS_ACCENTED: ExpressionSpecification = [
  "any",
  ["boolean", ["feature-state", "selected"], false],
  ["==", ["get", "__emphasis"], "primary"],
];

const IS_HOVERED: ExpressionSpecification = [
  "boolean",
  ["feature-state", "hovered"],
  false,
];

/* -------------------------------------------------------------------------- */
/* layer specs                                                                 */
/* -------------------------------------------------------------------------- */

export interface StyleInputs {
  layers: LayerConfig[];
  visibleGroups: string[];
  haloColor: string;
  casingColor: string;
}

export function buildLayers({
  layers,
  visibleGroups,
  haloColor,
  casingColor,
}: StyleInputs): Array<
  | FillLayerSpecification
  | LineLayerSpecification
  | CircleLayerSpecification
  | SymbolLayerSpecification
> {
  const color = colorExpression(layers);
  const visible = visibilityFilter(visibleGroups);

  const fill: FillLayerSpecification = {
    id: LAYER_IDS.fill,
    type: "fill",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_POLYGON),
    paint: {
      "fill-color": color,
      "fill-opacity": [
        "case",
        IS_ACCENTED,
        0.3,
        ["==", ["get", "__emphasis"], "secondary"],
        0.2,
        IS_HOVERED,
        0.22,
        0.12,
      ],
    },
  };

  const fillOutline: LineLayerSpecification = {
    id: LAYER_IDS.fillOutline,
    type: "line",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_POLYGON),
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": color,
      "line-width": ["case", IS_ACCENTED, 2.2, IS_HOVERED, 1.8, 1.1],
      "line-opacity": ["case", IS_ACCENTED, 1, 0.75],
    },
  };

  // Drawn beneath the line so a selected river reads clearly against water.
  const lineCasing: LineLayerSpecification = {
    id: LAYER_IDS.lineCasing,
    type: "line",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_LINE),
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": casingColor,
      "line-width": ["case", IS_ACCENTED, 8, 0],
      "line-opacity": ["case", IS_ACCENTED, 0.9, 0],
    },
  };

  const lineRelated: LineLayerSpecification = {
    id: LAYER_IDS.lineRelated,
    type: "line",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_LINE, IS_RELATED),
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": color,
      // Dashes separate "related" from "the thing you asked about" without
      // spending another colour (spec 3.4: visually distinct but accessible).
      "line-dasharray": [2, 1.6],
      "line-width": ["interpolate", ["linear"], ["zoom"], 4, 2, 10, 3.5],
      "line-opacity": 0.95,
    },
  };

  const line: LineLayerSpecification = {
    id: LAYER_IDS.line,
    type: "line",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_LINE, NOT_RELATED),
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": color,
      "line-width": [
        "interpolate",
        ["linear"],
        ["zoom"],
        3,
        ["case", IS_ACCENTED, 3, IS_HOVERED, 2.2, 1.6],
        8,
        ["case", IS_ACCENTED, 4.5, IS_HOVERED, 3.2, 2.2],
        13,
        ["case", IS_ACCENTED, 6, IS_HOVERED, 4.5, 3],
      ],
      "line-opacity": ["case", IS_ACCENTED, 1, IS_HOVERED, 0.95, 0.85],
    },
  };

  const circleHalo: CircleLayerSpecification = {
    id: LAYER_IDS.circleHalo,
    type: "circle",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_POINT),
    paint: {
      "circle-radius": ["case", IS_ACCENTED, 13, 0],
      "circle-color": haloColor,
      "circle-opacity": ["case", IS_ACCENTED, 0.22, 0],
    },
  };

  const circle: CircleLayerSpecification = {
    id: LAYER_IDS.circle,
    type: "circle",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_POINT),
    paint: {
      "circle-color": color,
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        3,
        ["case", IS_ACCENTED, 6, IS_HOVERED, 5, 3.5],
        10,
        ["case", IS_ACCENTED, 9, IS_HOVERED, 7.5, 5.5],
      ],
      "circle-stroke-color": casingColor,
      "circle-stroke-width": ["case", IS_ACCENTED, 2.5, 1.5],
      "circle-opacity": ["case", ["==", ["get", "__emphasis"], "secondary"], 0.85, 1],
    },
  };

  // Labels only for features the answer is about, plus hovered ones. Labelling
  // everything would fight the basemap's own labels (spec 6.1).
  const label: SymbolLayerSpecification = {
    id: LAYER_IDS.label,
    type: "symbol",
    source: ATLAS_SOURCE_ID,
    filter: and(visible, IS_FOCUSED),
    layout: {
      "text-field": ["get", "name"],
      "text-size": ["interpolate", ["linear"], ["zoom"], 4, 11, 10, 13],
      "text-offset": [0, 1.1],
      "text-anchor": "top",
      "text-max-width": 10,
      "text-allow-overlap": false,
      "text-padding": 4,
      "symbol-sort-key": ["case", ["==", ["get", "__emphasis"], "primary"], 0, 1],
    },
    paint: {
      "text-color": color,
      "text-halo-color": casingColor,
      "text-halo-width": 1.6,
      "text-opacity": ["case", ["==", ["get", "__emphasis"], "primary"], 1, 0.85],
    },
  };

  return [fill, fillOutline, lineCasing, lineRelated, line, circleHalo, circle, label];
}

/** Layers that respond to clicks and hover, topmost first. */
export const INTERACTIVE_LAYER_IDS: string[] = [
  LAYER_IDS.circle,
  LAYER_IDS.line,
  LAYER_IDS.lineRelated,
  LAYER_IDS.fill,
];
