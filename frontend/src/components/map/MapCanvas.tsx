"use client";

import { AlertTriangle, RotateCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { useAtlas } from "@/components/map/MapProvider";
import { fetchViewportFeatures } from "@/features/map/map-api";
import { useMapStore } from "@/stores/map-store";

/**
 * The persistent map surface.
 *
 * This component mounts the controller exactly once and then never unmounts
 * for the life of the workspace. Chat messages, panel transitions and
 * selection changes all flow through imperative controller calls, so none of
 * them re-create the MapLibre instance (spec 5.3).
 */
export function MapCanvas() {
  const containerRef = useRef<HTMLDivElement>(null);
  const { controller, config, configError, isLoadingConfig } = useAtlas();

  const setReady = useMapStore((s) => s.setReady);
  const setError = useMapStore((s) => s.setError);
  const setSelected = useMapStore((s) => s.setSelected);
  const setDetails = useMapStore((s) => s.setDetails);
  const setHovered = useMapStore((s) => s.setHovered);
  const setVisibleGroups = useMapStore((s) => s.setVisibleGroups);
  const visibleGroups = useMapStore((s) => s.visibleGroups);
  const theme = useMapStore((s) => s.theme);
  const mapError = useMapStore((s) => s.error);
  const ready = useMapStore((s) => s.ready);

  const [tileRetryKey, setTileRetryKey] = useState(0);

  // Abort controller for the in-flight viewport query, so panning quickly does
  // not pile up requests.
  const viewportRequest = useRef<AbortController | null>(null);
  const viewportTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  /* ---- mount the map once ------------------------------------------------ */
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !config) return;

    setVisibleGroups(config.layers.filter((l) => l.default_visible).map((l) => l.id));

    controller.mount(container, config, {
      onReady: () => {
        setReady(true);
        setError(null);
      },
      onError: (message) => setError(message),
      onViewportChange: (bbox, zoom) => {
        // Debounce: `moveend` fires once per gesture, but a kinetic pan can
        // emit several in quick succession.
        if (viewportTimer.current) clearTimeout(viewportTimer.current);
        viewportTimer.current = setTimeout(() => {
          viewportRequest.current?.abort();
          const request = new AbortController();
          viewportRequest.current = request;

          fetchViewportFeatures(bbox, zoom, request.signal)
            .then((collection) => controller.setViewportFeatures(collection.features))
            .catch(() => {
              /* a cancelled or oversized viewport query is not user-facing */
            });
        }, 180);
      },
      onFeatureClick: (entityId) => {
        controller.setSelected(entityId);
        setSelected(entityId);
        setDetails(entityId);
      },
      onBackgroundClick: () => {
        controller.setSelected(null);
        setSelected(null);
      },
      onHoverChange: setHovered,
    });

    return () => {
      if (viewportTimer.current) clearTimeout(viewportTimer.current);
      viewportRequest.current?.abort();
      controller.destroy();
      setReady(false);
    };
    // Mount-once by design: `config` is the only true dependency, and the
    // setters are stable zustand actions.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, controller, tileRetryKey]);

  /* ---- react to layer toggles ------------------------------------------- */
  useEffect(() => {
    if (!ready) return;
    controller.setVisibleGroups(visibleGroups);
  }, [controller, ready, visibleGroups]);

  /* ---- react to theme changes ------------------------------------------- */
  useEffect(() => {
    if (!ready) return;
    controller.refreshTheme();
  }, [controller, ready, theme]);

  /* ---- render ------------------------------------------------------------ */
  if (configError) {
    return (
      <div className="absolute inset-0 grid place-items-center bg-[var(--surface-sunk)] p-6">
        <div className="max-w-sm text-center">
          <AlertTriangle
            size={24}
            className="mx-auto mb-3 text-[var(--warning)]"
            aria-hidden="true"
          />
          <p className="t-title mb-1">The map could not be configured</p>
          <p className="t-meta mb-4 text-[var(--text-muted)]">
            The atlas service is unreachable. Search and chat need it too, so
            please check that the backend is running.
          </p>
          <Button variant="secondary" size="sm" onClick={() => window.location.reload()}>
            <RotateCw size={14} aria-hidden="true" />
            Reload
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="absolute inset-0">
      <div
        ref={containerRef}
        className="h-full w-full"
        // The canvas is a named region so screen-reader users can skip it.
        role="region"
        aria-label="Interactive geography map"
      />

      {/* Subtle readiness state. Never a blocking full-screen spinner — the
          chat must stay usable while tiles load (spec 3.1). */}
      {(isLoadingConfig || !ready) && !mapError ? (
        <div className="pointer-events-none absolute inset-0 bg-[var(--surface-sunk)]">
          <div className="absolute bottom-6 left-1/2 -translate-x-1/2">
            <span className="t-meta rounded-full bg-[var(--surface)] px-3 py-1.5 text-[var(--text-muted)] shadow-[var(--shadow-panel)]">
              Loading map…
            </span>
          </div>
        </div>
      ) : null}

      {/* Tile/style failure is shown separately from API errors, and is
          recoverable without losing the conversation (spec 10.6). */}
      {mapError ? (
        <div className="pointer-events-auto absolute bottom-6 left-1/2 z-[var(--z-map-ui)] w-[min(420px,calc(100vw-32px))] -translate-x-1/2">
          <div className="flex items-start gap-3 rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] p-3 shadow-[var(--shadow-panel)]">
            <AlertTriangle
              size={16}
              className="mt-0.5 shrink-0 text-[var(--warning)]"
              aria-hidden="true"
            />
            <div className="min-w-0 flex-1">
              <p className="t-ui">Map tiles failed to load</p>
              <p className="t-meta mt-0.5 text-[var(--text-muted)]">
                Your questions still work — answers and sources are unaffected.
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                setError(null);
                setTileRetryKey((k) => k + 1);
              }}
            >
              Retry
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
