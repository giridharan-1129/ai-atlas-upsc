/**
 * Runtime contract with the API.
 *
 * TypeScript types are erased at build time, so they prove nothing about what
 * actually arrives over the wire. Every response is parsed with Zod before the
 * app touches it (spec 5.5) - and the map-action union below is the allowlist
 * that decides what the browser is permitted to execute (spec 5.6).
 */

import { z } from "zod";

/* -------------------------------------------------------------------------- */
/* primitives                                                                  */
/* -------------------------------------------------------------------------- */

const longitude = z.number().min(-180).max(180);
const latitude = z.number().min(-90).max(90);

export const uuidSchema = z.string().uuid();

export const cameraTargetSchema = z.object({
  kind: z.enum(["point", "bounds"]),
  center: z.tuple([longitude, latitude]),
  bounds: z.tuple([longitude, latitude, longitude, latitude]).nullable().optional(),
  crosses_antimeridian: z.boolean().default(false),
});
export type CameraTarget = z.infer<typeof cameraTargetSchema>;

export const geometryInfoSchema = z.object({
  available: z.boolean(),
  kind: z.enum(["point", "line", "polygon"]).nullable().optional(),
  is_approximate: z.boolean().default(false),
  verification_status: z.string().nullable().optional(),
  version: z.number().int().nullable().optional(),
});

export const entitySummarySchema = z.object({
  id: uuidSchema,
  slug: z.string(),
  name: z.string(),
  entity_type: z.string(),
  summary: z.string().nullable().optional(),
  admin_regions: z.array(z.string()).default([]),
  geometry: geometryInfoSchema,
  camera: cameraTargetSchema.nullable().optional(),
  match_kind: z
    .enum(["exact", "alias", "fuzzy", "filter", "relation"])
    .nullable()
    .optional(),
});
export type EntitySummary = z.infer<typeof entitySummarySchema>;

export const sourceSchema = z.object({
  id: uuidSchema,
  title: z.string(),
  publisher: z.string().nullable().optional(),
  url: z.string().nullable().optional(),
  licence: z.string().nullable().optional(),
  retrieved_at: z.string().nullable().optional(),
});
export type Source = z.infer<typeof sourceSchema>;

export const factSchema = z.object({
  key: z.string(),
  label: z.string(),
  value: z.string(),
  unit: z.string().nullable().optional(),
  source_id: uuidSchema.nullable().optional(),
  verification_status: z.string(),
});
export type Fact = z.infer<typeof factSchema>;

export const adminRegionSchema = z.object({
  code: z.string(),
  name: z.string(),
  region_type: z.string(),
  membership: z.string(),
});

export const relatedEntitySchema = z.object({
  relation_type: z.string(),
  direction: z.enum(["outgoing", "incoming"]),
  entity: entitySummarySchema,
  note: z.string().nullable().optional(),
  source_id: uuidSchema.nullable().optional(),
});
export type RelatedEntity = z.infer<typeof relatedEntitySchema>;

export const entityDetailSchema = entitySummarySchema.extend({
  country_code: z.string().nullable().optional(),
  state_code: z.string().nullable().optional(),
  status: z.string(),
  aliases: z.array(z.string()).default([]),
  facts: z.array(factSchema).default([]),
  regions: z.array(adminRegionSchema).default([]),
  sources: z.array(sourceSchema).default([]),
  data_version: z.string(),
  last_verified_at: z.string().nullable().optional(),
});
export type EntityDetail = z.infer<typeof entityDetailSchema>;

/* -------------------------------------------------------------------------- */
/* map actions - THE allowlist                                                 */
/* -------------------------------------------------------------------------- */

/**
 * Strict union. `z.discriminatedUnion` rejects any unknown `type` outright,
 * and because every member is `.strict()`, an action carrying extra fields
 * (for example injected coordinates) also fails.
 */
export const mapActionSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("fly_to_entity"), entity_id: uuidSchema }).strict(),
  z
    .object({
      type: z.literal("fit_entities"),
      entity_ids: z.array(uuidSchema).min(1).max(500),
      max_zoom: z.number().min(0).max(24).nullable().optional(),
    })
    .strict(),
  z
    .object({
      type: z.literal("highlight_entities"),
      entity_ids: z.array(uuidSchema).min(1).max(500),
      emphasis: z.enum(["primary", "secondary"]).default("primary"),
    })
    .strict(),
  z.object({ type: z.literal("show_entity_details"), entity_id: uuidSchema }).strict(),
  z.object({ type: z.literal("clear_selection") }).strict(),
  z.object({ type: z.literal("reset_view") }).strict(),
]);
export type MapAction = z.infer<typeof mapActionSchema>;

/* -------------------------------------------------------------------------- */
/* chat                                                                        */
/* -------------------------------------------------------------------------- */

export const clarificationSchema = z.object({
  question: z.string(),
  options: z
    .array(
      z.object({
        entity_id: uuidSchema,
        label: z.string(),
        description: z.string().nullable().optional(),
      }),
    )
    .default([]),
});
export type Clarification = z.infer<typeof clarificationSchema>;

export const chatResponseSchema = z.object({
  request_id: z.string(),
  conversation_id: z.string().nullable().optional(),
  status: z.enum([
    "resolved",
    "clarification_required",
    "not_found",
    "out_of_scope",
    "partial",
  ]),
  answer: z.string(),
  entities: z.array(entitySummarySchema).default([]),
  related: z.array(relatedEntitySchema).default([]),
  map_actions: z.array(mapActionSchema).default([]),
  sources: z.array(sourceSchema).default([]),
  clarification: clarificationSchema.nullable().optional(),
  diagnostic_code: z.string().nullable().optional(),
  resolution_path: z.enum(["deterministic", "ai", "ai_fallback"]).default("deterministic"),
  has_approximate_geometry: z.boolean().default(false),
});
export type ChatResponse = z.infer<typeof chatResponseSchema>;

/* -------------------------------------------------------------------------- */
/* map config & features                                                       */
/* -------------------------------------------------------------------------- */

export const layerConfigSchema = z.object({
  id: z.string(),
  label: z.string(),
  entity_types: z.array(z.string()),
  default_visible: z.boolean().default(true),
  min_zoom: z.number().default(0),
  max_zoom: z.number().default(24),
  color: z.string(),
  selectable: z.boolean().default(true),
});
export type LayerConfig = z.infer<typeof layerConfigSchema>;

export const mapConfigSchema = z.object({
  style_url: z.string().url(),
  attribution: z.string(),
  camera: z.object({
    center: z.tuple([longitude, latitude]),
    zoom: z.number(),
    min_zoom: z.number(),
    max_zoom: z.number(),
  }),
  layers: z.array(layerConfigSchema),
  limits: z.object({
    max_features: z.number().int(),
    max_bbox_area_sq_deg: z.number(),
    max_action_entities: z.number().int(),
  }),
  layer_registry_version: z.string(),
  data_version: z.string(),
});
export type MapConfig = z.infer<typeof mapConfigSchema>;

export const mapFeatureSchema = z.object({
  type: z.literal("Feature"),
  id: z.string(),
  // Geometry is passed straight to MapLibre; validating every coordinate would
  // cost more than it buys, so we check the shape and let the renderer reject
  // anything malformed.
  geometry: z.object({ type: z.string(), coordinates: z.unknown() }).passthrough(),
  properties: z.object({
    entity_id: uuidSchema,
    slug: z.string(),
    name: z.string(),
    entity_type: z.string(),
    group: z.string(),
    geometry_kind: z.enum(["point", "line", "polygon"]),
    is_approximate: z.boolean(),
  }),
});
export type MapFeature = z.infer<typeof mapFeatureSchema>;

export const mapFeatureCollectionSchema = z.object({
  type: z.literal("FeatureCollection"),
  features: z.array(mapFeatureSchema),
  data_version: z.string(),
  truncated: z.boolean().default(false),
  returned: z.number().int().default(0),
});
export type MapFeatureCollection = z.infer<typeof mapFeatureCollectionSchema>;

export const searchResponseSchema = z.object({
  query: z.string(),
  results: z.array(entitySummarySchema),
  has_more: z.boolean(),
  next_cursor: z.string().nullable().optional(),
});
export type SearchResponse = z.infer<typeof searchResponseSchema>;

export const relationsResponseSchema = z.object({
  entity: entitySummarySchema,
  relations: z.array(relatedEntitySchema),
  sources: z.array(sourceSchema).default([]),
  coverage_is_partial: z.boolean().default(true),
});
export type RelationsResponse = z.infer<typeof relationsResponseSchema>;

export const errorResponseSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    retryable: z.boolean().default(false),
    details: z.record(z.unknown()).default({}),
  }),
  request_id: z.string(),
});
