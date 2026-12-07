import { apiClient, query } from "@/lib/api-client";
import {
  mapConfigSchema,
  mapFeatureCollectionSchema,
  type MapConfig,
  type MapFeatureCollection,
} from "@/features/shared/schemas";

export function fetchMapConfig(signal?: AbortSignal): Promise<MapConfig> {
  return apiClient.get("/map/config", mapConfigSchema, { signal });
}

/** Viewport query for background layer rendering. */
export function fetchViewportFeatures(
  bbox: [number, number, number, number],
  zoom: number,
  signal?: AbortSignal,
): Promise<MapFeatureCollection> {
  const [west, south, east, north] = bbox;
  return apiClient.get(
    `/map/features${query({
      bbox: `${west.toFixed(4)},${south.toFixed(4)},${east.toFixed(4)},${north.toFixed(4)}`,
      zoom: zoom.toFixed(2),
    })}`,
    mapFeatureCollectionSchema,
    { signal },
  );
}

/** Geometry for a specific, bounded set of entities (what an answer highlights). */
export function fetchFeaturesByIds(
  entityIds: string[],
  zoom: number,
  signal?: AbortSignal,
): Promise<MapFeatureCollection> {
  return apiClient.get(
    `/map/features${query({ entity_ids: entityIds.join(","), zoom: zoom.toFixed(2) })}`,
    mapFeatureCollectionSchema,
    { signal },
  );
}
