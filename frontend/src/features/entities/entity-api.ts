import { apiClient, query } from "@/lib/api-client";
import {
  entityDetailSchema,
  relationsResponseSchema,
  searchResponseSchema,
  type EntityDetail,
  type RelationsResponse,
  type SearchResponse,
} from "@/features/shared/schemas";

export function fetchEntity(
  entityId: string,
  signal?: AbortSignal,
): Promise<EntityDetail> {
  return apiClient.get(`/entities/${entityId}`, entityDetailSchema, { signal });
}

export function fetchEntityRelations(
  entityId: string,
  signal?: AbortSignal,
): Promise<RelationsResponse> {
  return apiClient.get(
    `/entities/${entityId}/relations`,
    relationsResponseSchema,
    { signal },
  );
}

export function searchEntities(
  q: string,
  options: { limit?: number; type?: string; signal?: AbortSignal } = {},
): Promise<SearchResponse> {
  return apiClient.get(
    `/search${query({ q, limit: options.limit ?? 8, type: options.type })}`,
    searchResponseSchema,
    { signal: options.signal },
  );
}
