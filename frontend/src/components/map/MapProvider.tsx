"use client";

import { useQuery } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
} from "react";

import { fetchFeaturesByIds, fetchMapConfig } from "@/features/map/map-api";
import type { ChatResponse, MapConfig } from "@/features/shared/schemas";
import { useIsDesktop } from "@/hooks/useMediaQuery";
import type { PanelInsets } from "@/map/camera-policy";
import { MapController } from "@/map/map-controller";
import { emphasisFromActions, entityIndex } from "@/stores/chat-store";
import { useMapStore } from "@/stores/map-store";

/* -------------------------------------------------------------------------- */
/* layout constants — must match the CSS, since the camera depends on them     */
/* -------------------------------------------------------------------------- */

export const RAIL_WIDTH = 56;
export const CHAT_WIDTH = 380;
export const DETAILS_WIDTH = 360;
export const SHEET_PEEK = 84;

interface AtlasContextValue {
  controller: MapController;
  config: MapConfig | undefined;
  configError: Error | null;
  isLoadingConfig: boolean;
  /** Current UI insets, so the camera frames features in the VISIBLE map. */
  getInsets: () => PanelInsets;
  /** Apply a validated chat response to the map. */
  applyChatResponse: (response: ChatResponse, sequence: number) => void;
  /** Focus one entity (from a result card, a map click or a search hit). */
  focusEntity: (entityId: string, options?: { force?: boolean }) => void;
}

const AtlasContext = createContext<AtlasContextValue | null>(null);

export function useAtlas(): AtlasContextValue {
  const value = useContext(AtlasContext);
  if (!value) throw new Error("useAtlas must be used inside <MapProvider>");
  return value;
}

export function MapProvider({ children }: { children: React.ReactNode }) {
  // One controller for the lifetime of the workspace. A ref, never state, so
  // the mutable map object can never trigger a re-render (spec 5.3).
  const controllerRef = useRef<MapController | null>(null);
  if (controllerRef.current === null) controllerRef.current = new MapController();
  const controller = controllerRef.current;

  const isDesktop = useIsDesktop();

  const {
    data: config,
    error: configError,
    isLoading: isLoadingConfig,
  } = useQuery({
    queryKey: ["map-config"],
    queryFn: ({ signal }) => fetchMapConfig(signal),
    staleTime: 60 * 60 * 1000,
  });

  /**
   * Insets are read lazily at camera time rather than captured in a closure,
   * so a panel opened between request and response is still accounted for.
   */
  const getInsets = useCallback((): PanelInsets => {
    const { detailsEntityId, chatExpanded, sheetDetent } = useMapStore.getState();
    if (isDesktop) {
      return {
        top: 0,
        right: detailsEntityId ? DETAILS_WIDTH + 16 : 0,
        bottom: 0,
        left: RAIL_WIDTH + CHAT_WIDTH + 16,
      };
    }
    const bottom =
      sheetDetent === "full"
        ? Math.round((typeof window !== "undefined" ? window.innerHeight : 800) * 0.6)
        : sheetDetent === "half"
          ? Math.round((typeof window !== "undefined" ? window.innerHeight : 800) * 0.5)
          : SHEET_PEEK;
    return { top: 56, right: 0, bottom, left: 0 };
    // `chatExpanded` is read for completeness on desktop collapse handling.
    void chatExpanded;
  }, [isDesktop]);

  /**
   * Execute a response: fetch the geometry it references, install it as the
   * focus set, then run the validated actions through the camera policy.
   */
  const applyChatResponse = useCallback(
    (response: ChatResponse, sequence: number) => {
      const store = useMapStore.getState();
      const index = entityIndex(response);
      const { primary, secondary } = emphasisFromActions(response.map_actions);

      // No actions means no camera movement, by design: ambiguous, not-found
      // and out-of-scope answers leave the map exactly as it was.
      if (response.map_actions.length === 0) {
        if (response.status === "clarification_required" || response.status === "not_found") {
          return;
        }
      }

      const geometryIds = Array.from(
        new Set([
          ...primary,
          ...secondary,
          ...response.entities.filter((e) => e.geometry.available).map((e) => e.id),
        ]),
      ).slice(0, 200);

      const run = () => {
        const result = controller.executeActions(response.map_actions, index, {
          sequence,
          insets: getInsets(),
        });
        if (result.selected) {
          controller.setSelected(result.selected);
          store.setSelected(result.selected);
        }
        if (result.detailsFor) store.setDetails(result.detailsFor);
      };

      if (geometryIds.length === 0) {
        run();
        return;
      }

      fetchFeaturesByIds(geometryIds, controller.getZoom())
        .then((collection) => {
          controller.setFocus(collection.features, primary, secondary);
          run();
        })
        .catch(() => {
          // Geometry fetch failed: still answer and still move the camera
          // using the server-derived targets, just without the overlay.
          run();
        });
    },
    [controller, getInsets],
  );

  const focusEntity = useCallback(
    (entityId: string, options?: { force?: boolean }) => {
      const store = useMapStore.getState();
      controller.setSelected(entityId);
      store.setSelected(entityId);
      store.setDetails(entityId);

      fetchFeaturesByIds([entityId], controller.getZoom())
        .then((collection) => {
          controller.setFocus(collection.features, [entityId], []);
          const feature = collection.features[0];
          if (!feature) return;
          // Derive the camera target from the geometry we just received so a
          // map click frames the feature the same way a chat answer does.
          const bounds = boundsOfGeoJson(feature.geometry as GeoJsonGeometry);
          if (!bounds) return;
          const isPoint = feature.properties.geometry_kind === "point";
          controller.moveCamera(
            {
              kind: isPoint ? "point" : "bounds",
              center: [(bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2],
              bounds: isPoint ? null : bounds,
              crosses_antimeridian: false,
            },
            {
              entityType: feature.properties.entity_type,
              insets: getInsets(),
              force: options?.force,
            },
          );
        })
        .catch(() => {
          /* selection still applies; the camera simply does not move */
        });
    },
    [controller, getInsets],
  );

  const value = useMemo<AtlasContextValue>(
    () => ({
      controller,
      config,
      configError: (configError as Error) ?? null,
      isLoadingConfig,
      getInsets,
      applyChatResponse,
      focusEntity,
    }),
    [controller, config, configError, isLoadingConfig, getInsets, applyChatResponse, focusEntity],
  );

  return <AtlasContext.Provider value={value}>{children}</AtlasContext.Provider>;
}

/* -------------------------------------------------------------------------- */
/* geometry helpers                                                            */
/* -------------------------------------------------------------------------- */

type GeoJsonGeometry = { type: string; coordinates: unknown };

/** Bounding box of an arbitrary GeoJSON geometry, or null when unusable. */
function boundsOfGeoJson(
  geometry: GeoJsonGeometry,
): [number, number, number, number] | null {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;

  const visit = (node: unknown): void => {
    if (!Array.isArray(node)) return;
    if (typeof node[0] === "number" && typeof node[1] === "number") {
      const [lng, lat] = node as [number, number];
      west = Math.min(west, lng);
      east = Math.max(east, lng);
      south = Math.min(south, lat);
      north = Math.max(north, lat);
      return;
    }
    for (const child of node) visit(child);
  };

  visit(geometry.coordinates);
  if (!Number.isFinite(west) || !Number.isFinite(north)) return null;
  return [west, south, east, north];
}
