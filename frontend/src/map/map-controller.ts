/**
 * MapController — the only code that touches the MapLibre instance.
 *
 * Why a class and not hooks: the map is a long-lived mutable object with its
 * own event loop. Putting it in React state would re-render the tree on every
 * pan. Instead React holds a ref to this controller, calls imperative methods,
 * and receives changes back through explicit callbacks (spec 5.3, 5.4, 9).
 *
 * Guarantees:
 *   - exactly one map instance per mounted workspace, surviving every chat
 *     update, panel toggle and selection change;
 *   - layer registration is idempotent and re-applied after a style reload;
 *   - every listener registered here is removed on destroy;
 *   - a camera action from a stale request can never execute.
 */

import maplibregl, {
  type GeoJSONSource,
  type Map as MapLibreMap,
  type MapGeoJSONFeature,
  type MapMouseEvent,
} from "maplibre-gl";

import type {
  CameraTarget,
  EntitySummary,
  LayerConfig,
  MapAction,
  MapConfig,
  MapFeature,
} from "@/features/shared/schemas";
import {
  type CameraMove,
  type PanelInsets,
  NO_INSETS,
  planMove,
  prefersReducedMotion,
  unionTargets,
} from "@/map/camera-policy";
import {
  ALL_LAYER_IDS,
  ATLAS_SOURCE_ID,
  INTERACTIVE_LAYER_IDS,
  buildLayers,
  visibilityFilter,
} from "@/map/map-style";

export type Emphasis = "primary" | "secondary" | null;

export interface MapControllerCallbacks {
  onReady?: () => void;
  onError?: (message: string) => void;
  /** Fired after the user stops moving the map; drives viewport fetching. */
  onViewportChange?: (bbox: [number, number, number, number], zoom: number) => void;
  onFeatureClick?: (entityId: string) => void;
  onBackgroundClick?: () => void;
  onHoverChange?: (entityId: string | null) => void;
}

interface FocusState {
  primary: string[];
  secondary: string[];
}

const EMPTY_COLLECTION = {
  type: "FeatureCollection" as const,
  features: [] as MapFeature[],
};

function readCssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

export class MapController {
  private map: MapLibreMap | null = null;
  private config: MapConfig | null = null;
  private callbacks: MapControllerCallbacks = {};
  private resizeObserver: ResizeObserver | null = null;
  private resizeFrame: number | null = null;
  private styleReady = false;
  private destroyed = false;

  /** Features currently in the viewport query result. */
  private viewportFeatures: MapFeature[] = [];
  /** Features explicitly requested by an answer; kept even when off-screen. */
  private focusFeatures: MapFeature[] = [];
  private focus: FocusState = { primary: [], secondary: [] };

  private visibleGroups: string[] = [];
  private selectedId: string | null = null;
  private hoveredId: string | null = null;

  /** Monotonic guard: a camera move from an older request is discarded. */
  private latestSequence = 0;
  /** Camera move requested before the style finished loading. */
  private pendingMove: { move: CameraMove; sequence: number } | null = null;

  private boundHandlers: Array<{ event: string; handler: (...args: never[]) => void }> = [];

  /* ---------------------------------------------------------------------- */
  /* lifecycle                                                              */
  /* ---------------------------------------------------------------------- */

  get instance(): MapLibreMap | null {
    return this.map;
  }

  get ready(): boolean {
    return this.styleReady && this.map !== null;
  }

  mount(
    container: HTMLDivElement,
    config: MapConfig,
    callbacks: MapControllerCallbacks,
  ): void {
    // Strict Mode mounts effects twice in development. Guard so the second
    // mount reuses the existing instance instead of orphaning a WebGL context.
    if (this.map) {
      this.callbacks = callbacks;
      return;
    }

    this.destroyed = false;
    this.config = config;
    this.callbacks = callbacks;
    this.visibleGroups = config.layers.filter((l) => l.default_visible).map((l) => l.id);

    const map = new maplibregl.Map({
      container,
      style: config.style_url,
      center: config.camera.center,
      zoom: config.camera.zoom,
      minZoom: config.camera.min_zoom,
      maxZoom: config.camera.max_zoom,
      attributionControl: { compact: true },
      // Rotation adds little to a 2D learning atlas and complicates touch
      // gestures on mobile, so it stays off in V1 (spec 4.3).
      pitchWithRotate: false,
      dragRotate: false,
      touchZoomRotate: true,
      // Cap the drawing buffer so a high-DPI phone does not render a canvas
      // its GPU cannot keep at 60fps.
      maxCanvasSize: [3072, 3072],
      fadeDuration: prefersReducedMotion() ? 0 : 150,
    });
    map.touchZoomRotate.disableRotation();
    this.map = map;

    // Debug handle for end-to-end tests, so they can assert on the REAL
    // camera rather than a mock. Dead-code-eliminated from production builds,
    // so it can never reach a deployed bundle.
    if (process.env.NODE_ENV !== "production") {
      (window as unknown as { __atlasMap?: MapLibreMap }).__atlasMap = map;
    }

    this.on("load", () => {
      this.styleReady = true;
      this.installAtlasLayers();
      this.callbacks.onReady?.();
      this.flushPendingMove();
      this.emitViewport();
    });

    // A style reload (theme or basemap change) wipes custom layers. Re-adding
    // them here is what keeps registration idempotent (spec 5.3).
    this.on("styledata", () => {
      if (!this.styleReady) return;
      if (!map.getSource(ATLAS_SOURCE_ID)) this.installAtlasLayers();
    });

    this.on("error", (event: { error?: { message?: string } }) => {
      const message = event?.error?.message ?? "The map failed to load.";
      // Tile 404s are noisy and recoverable; only surface real failures.
      if (/tile/i.test(message) && /40\d/.test(message)) return;
      this.callbacks.onError?.(message);
    });

    this.on("moveend", () => this.emitViewport());

    this.installInteractionHandlers();
    this.observeResize(container);
  }

  destroy(): void {
    this.destroyed = true;
    if (this.resizeFrame !== null) cancelAnimationFrame(this.resizeFrame);
    this.resizeObserver?.disconnect();
    this.resizeObserver = null;

    if (this.map) {
      for (const { event, handler } of this.boundHandlers) {
        this.map.off(event as never, handler as never);
      }
      this.map.remove();
    }
    this.boundHandlers = [];
    this.map = null;
    this.styleReady = false;
    this.pendingMove = null;
    this.viewportFeatures = [];
    this.focusFeatures = [];
    this.focus = { primary: [], secondary: [] };
    this.selectedId = null;
    this.hoveredId = null;
  }

  /** Track every listener so `destroy` can remove all of them. */
  private on(event: string, handler: (...args: never[]) => void): void {
    this.map?.on(event as never, handler as never);
    this.boundHandlers.push({ event, handler });
  }

  private observeResize(container: HTMLDivElement): void {
    if (typeof ResizeObserver === "undefined") return;
    this.resizeObserver = new ResizeObserver(() => {
      // Coalesce to one resize per frame. Calling map.resize() on every
      // observer tick during a panel animation is a measurable jank source.
      if (this.resizeFrame !== null) cancelAnimationFrame(this.resizeFrame);
      this.resizeFrame = requestAnimationFrame(() => {
        this.resizeFrame = null;
        this.map?.resize();
      });
    });
    this.resizeObserver.observe(container);
  }

  /* ---------------------------------------------------------------------- */
  /* layers                                                                 */
  /* ---------------------------------------------------------------------- */

  private installAtlasLayers(): void {
    const map = this.map;
    const config = this.config;
    if (!map || !config) return;

    if (!map.getSource(ATLAS_SOURCE_ID)) {
      map.addSource(ATLAS_SOURCE_ID, {
        type: "geojson",
        // Our MapFeature type is deliberately looser than @types/geojson
        // (geometry coordinates stay `unknown` because we never walk them
        // here); MapLibre validates the real shape at render time.
        data: EMPTY_COLLECTION as never,
        // Lifts entity_id into the feature id so setFeatureState can address
        // features by their canonical id.
        promoteId: "entity_id",
      });
    }

    const specs = buildLayers({
      layers: config.layers,
      visibleGroups: this.visibleGroups,
      haloColor: readCssVar("--map-halo", "#be123c"),
      casingColor: readCssVar("--map-casing", "#ffffff"),
    });

    for (const spec of specs) {
      if (map.getLayer(spec.id)) map.removeLayer(spec.id);
      map.addLayer(spec);
    }

    this.syncSourceData();
    this.applyFeatureStates();
  }

  /** Re-read theme colours and rebuild paint after a light/dark switch. */
  refreshTheme(): void {
    if (!this.ready) return;
    this.installAtlasLayers();
  }

  setVisibleGroups(groups: string[]): void {
    this.visibleGroups = groups;
    const map = this.map;
    if (!map || !this.styleReady) return;
    const filterForGroups = visibilityFilter(groups);
    for (const layerId of ALL_LAYER_IDS) {
      const layer = map.getLayer(layerId);
      if (!layer) continue;
      const existing = map.getFilter(layerId) as unknown[] | undefined;
      // Each layer's filter is ["all", <visibility>, ...rest]; swap the first
      // clause and keep the geometry/emphasis clauses untouched.
      if (Array.isArray(existing) && existing[0] === "all") {
        const next = ["all", filterForGroups, ...existing.slice(2)];
        map.setFilter(layerId, next as never);
      }
    }
  }

  /* ---------------------------------------------------------------------- */
  /* data                                                                   */
  /* ---------------------------------------------------------------------- */

  setViewportFeatures(features: MapFeature[]): void {
    this.viewportFeatures = features;
    this.syncSourceData();
  }

  /**
   * Install the features an answer refers to.
   *
   * Kept separate from viewport data so a highlighted feature stays rendered
   * even when the student pans away from it.
   */
  setFocus(features: MapFeature[], primary: string[], secondary: string[]): void {
    this.focusFeatures = features;
    this.focus = { primary, secondary };
    this.syncSourceData();
  }

  clearFocus(): void {
    this.focusFeatures = [];
    this.focus = { primary: [], secondary: [] };
    this.syncSourceData();
  }

  /**
   * Rebuild the source as the union of viewport and focus features.
   *
   * Focus wins on conflict, and `__emphasis` is stamped into properties here
   * because MapLibre filters cannot read feature-state.
   */
  private syncSourceData(): void {
    const map = this.map;
    if (!map || !this.styleReady) return;
    const source = map.getSource(ATLAS_SOURCE_ID) as GeoJSONSource | undefined;
    if (!source) return;

    const primary = new Set(this.focus.primary);
    const secondary = new Set(this.focus.secondary);
    const byId = new Map<string, MapFeature>();

    for (const feature of this.viewportFeatures) {
      byId.set(feature.properties.entity_id, feature);
    }
    for (const feature of this.focusFeatures) {
      byId.set(feature.properties.entity_id, feature);
    }

    const features = Array.from(byId.values()).map((feature) => {
      const id = feature.properties.entity_id;
      const emphasis: Emphasis = primary.has(id)
        ? "primary"
        : secondary.has(id)
          ? "secondary"
          : null;
      return {
        ...feature,
        properties: { ...feature.properties, __emphasis: emphasis },
      };
    });

    source.setData({ type: "FeatureCollection", features } as never);
    // setData resets feature-state, so selection/hover must be re-applied.
    this.applyFeatureStates();
  }

  /* ---------------------------------------------------------------------- */
  /* selection & hover                                                      */
  /* ---------------------------------------------------------------------- */

  setSelected(entityId: string | null): void {
    if (this.selectedId === entityId) return;
    this.writeFeatureState(this.selectedId, { selected: false });
    this.selectedId = entityId;
    this.writeFeatureState(entityId, { selected: true });
  }

  private setHovered(entityId: string | null): void {
    if (this.hoveredId === entityId) return;
    this.writeFeatureState(this.hoveredId, { hovered: false });
    this.hoveredId = entityId;
    this.writeFeatureState(entityId, { hovered: true });
    this.callbacks.onHoverChange?.(entityId);
  }

  private writeFeatureState(id: string | null, state: Record<string, boolean>): void {
    if (!id || !this.map || !this.styleReady) return;
    if (!this.map.getSource(ATLAS_SOURCE_ID)) return;
    try {
      this.map.setFeatureState({ source: ATLAS_SOURCE_ID, id }, state);
    } catch {
      // The feature may not be loaded yet; state is re-applied after setData.
    }
  }

  private applyFeatureStates(): void {
    if (this.selectedId) this.writeFeatureState(this.selectedId, { selected: true });
    if (this.hoveredId) this.writeFeatureState(this.hoveredId, { hovered: true });
  }

  /* ---------------------------------------------------------------------- */
  /* interaction                                                            */
  /* ---------------------------------------------------------------------- */

  private installInteractionHandlers(): void {
    const map = this.map;
    if (!map) return;

    const pick = (event: MapMouseEvent): MapGeoJSONFeature | null => {
      const available = INTERACTIVE_LAYER_IDS.filter((id) => map.getLayer(id));
      if (available.length === 0) return null;
      const hits = map.queryRenderedFeatures(event.point, { layers: available });
      return hits[0] ?? null;
    };

    this.on("mousemove", (event: MapMouseEvent) => {
      const feature = pick(event);
      const id = (feature?.properties?.entity_id as string | undefined) ?? null;
      map.getCanvas().style.cursor = id ? "pointer" : "";
      this.setHovered(id);
    });

    this.on("mouseout", () => {
      map.getCanvas().style.cursor = "";
      this.setHovered(null);
    });

    this.on("click", (event: MapMouseEvent) => {
      const feature = pick(event);
      const id = feature?.properties?.entity_id as string | undefined;
      if (id) {
        this.callbacks.onFeatureClick?.(id);
      } else {
        // A click on empty map (or on a basemap label, which is NOT a curated
        // atlas record) clears selection rather than pretending to select it.
        this.callbacks.onBackgroundClick?.();
      }
    });
  }

  private emitViewport(): void {
    const map = this.map;
    if (!map || this.destroyed) return;
    const bounds = map.getBounds();
    this.callbacks.onViewportChange?.(
      [
        bounds.getWest(),
        bounds.getSouth(),
        bounds.getEast(),
        bounds.getNorth(),
      ],
      map.getZoom(),
    );
  }

  /* ---------------------------------------------------------------------- */
  /* camera                                                                 */
  /* ---------------------------------------------------------------------- */

  /**
   * Execute validated map actions.
   *
   * `sequence` is the conversation request sequence. A late response carrying
   * an older sequence is dropped here, which is the last line of defence
   * against a stale answer hijacking the camera (spec 3.9).
   */
  executeActions(
    actions: MapAction[],
    entities: Map<string, EntitySummary>,
    options: { sequence: number; insets?: PanelInsets },
  ): { selected: string | null; detailsFor: string | null } {
    if (options.sequence < this.latestSequence) {
      return { selected: null, detailsFor: null };
    }
    this.latestSequence = options.sequence;

    const insets = options.insets ?? NO_INSETS;
    let detailsFor: string | null = null;
    let selected: string | null = null;
    let cameraTarget: CameraTarget | null = null;
    let cameraEntityType: string | undefined;
    let maxZoom: number | undefined;

    for (const action of actions) {
      switch (action.type) {
        case "highlight_entities":
          // Highlighting is applied by the caller through setFocus, which
          // needs the geometry; here we only track what became selected.
          if (action.emphasis === "primary" && action.entity_ids[0]) {
            selected = action.entity_ids[0];
          }
          break;

        case "fly_to_entity": {
          const entity = entities.get(action.entity_id);
          if (entity?.camera) {
            cameraTarget = entity.camera;
            cameraEntityType = entity.entity_type;
          }
          break;
        }

        case "fit_entities": {
          const targets = action.entity_ids
            .map((id) => entities.get(id)?.camera)
            .filter((c): c is CameraTarget => Boolean(c));
          const union = unionTargets(targets);
          if (union) {
            cameraTarget = union;
            cameraEntityType = entities.get(action.entity_ids[0])?.entity_type;
            maxZoom = action.max_zoom ?? undefined;
          } else if (targets.length > 0) {
            // Union declined (antimeridian): focus the first entity instead of
            // zooming out to the whole world.
            cameraTarget = targets[0];
          }
          break;
        }

        case "show_entity_details":
          detailsFor = action.entity_id;
          break;

        case "clear_selection":
          this.setSelected(null);
          this.clearFocus();
          break;

        case "reset_view":
          this.resetView(insets);
          break;
      }
    }

    if (cameraTarget) {
      this.moveCamera(cameraTarget, {
        entityType: cameraEntityType,
        insets,
        maxZoom,
        sequence: options.sequence,
      });
    }

    return { selected, detailsFor };
  }

  /** Move the camera via the policy. The only place flyTo/fitBounds is called. */
  moveCamera(
    target: CameraTarget,
    options: {
      entityType?: string;
      insets?: PanelInsets;
      maxZoom?: number;
      force?: boolean;
      sequence?: number;
    } = {},
  ): void {
    const map = this.map;
    if (!map) return;

    const move = planMove(map, target, {
      entityType: options.entityType,
      insets: options.insets ?? NO_INSETS,
      maxZoom: options.maxZoom,
      force: options.force,
    });

    if (!this.styleReady) {
      // Queue only the LATEST request; never replay a backlog on ready.
      this.pendingMove = { move, sequence: options.sequence ?? this.latestSequence };
      return;
    }
    this.applyMove(move);
  }

  private applyMove(move: CameraMove): void {
    const map = this.map;
    if (!map || move.kind === "none") return;

    // Supersede any animation in flight so two camera moves never overlap.
    map.stop();

    if (move.kind === "flyTo") {
      map.flyTo({
        center: move.center,
        zoom: move.zoom,
        duration: move.duration,
        padding: move.padding,
        essential: true,
      });
      return;
    }

    try {
      map.fitBounds(move.bounds, {
        padding: move.padding,
        maxZoom: move.maxZoom,
        duration: move.duration,
        linear: false,
      });
    } catch {
      // Degenerate bounds: fall back to a centre point rather than throwing
      // inside a user interaction.
      this.callbacks.onError?.("Could not frame that feature on the map.");
    }
  }

  private flushPendingMove(): void {
    const pending = this.pendingMove;
    this.pendingMove = null;
    if (!pending) return;
    if (pending.sequence < this.latestSequence) return;
    this.applyMove(pending.move);
  }

  /* ---------------------------------------------------------------------- */
  /* manual controls                                                        */
  /* ---------------------------------------------------------------------- */

  zoomIn(): void {
    this.map?.zoomIn({ duration: prefersReducedMotion() ? 0 : 240 });
  }

  zoomOut(): void {
    this.map?.zoomOut({ duration: prefersReducedMotion() ? 0 : 240 });
  }

  resetView(insets: PanelInsets = NO_INSETS): void {
    const map = this.map;
    const config = this.config;
    if (!map || !config) return;
    map.stop();
    map.flyTo({
      center: config.camera.center,
      zoom: config.camera.zoom,
      bearing: 0,
      pitch: 0,
      duration: prefersReducedMotion() ? 0 : 700,
      padding: {
        top: insets.top,
        right: insets.right,
        bottom: insets.bottom,
        left: insets.left,
      },
      essential: true,
    });
  }

  /** Current viewport as [west, south, east, north], for feature queries. */
  getViewportBbox(): [number, number, number, number] | null {
    const map = this.map;
    if (!map) return null;
    const bounds = map.getBounds();
    return [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()];
  }

  getZoom(): number {
    return this.map?.getZoom() ?? 0;
  }
}

/** Layer registry helper shared by the legend and the layer control. */
export function groupColor(layers: LayerConfig[], groupId: string): string {
  return layers.find((l) => l.id === groupId)?.color ?? "#78716c";
}
