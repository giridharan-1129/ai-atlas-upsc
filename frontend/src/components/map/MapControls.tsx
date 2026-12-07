"use client";

import { Home, Layers, Maximize2, Minimize2, Minus, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { IconButton } from "@/components/ui/IconButton";
import { useAtlas } from "@/components/map/MapProvider";
import { useMapStore } from "@/stores/map-store";

/**
 * Floating map controls.
 *
 * Kept to the five things a student actually needs (spec 4.3): zoom, reset to
 * the default India view, layers and fullscreen. No measurement, drawing or
 * GIS tooling in V1.
 */
export function MapControls() {
  const { controller, getInsets } = useAtlas();
  const ready = useMapStore((s) => s.ready);
  const layerPanelOpen = useMapStore((s) => s.layerPanelOpen);
  const setLayerPanelOpen = useMapStore((s) => s.setLayerPanelOpen);

  const [isFullscreen, setIsFullscreen] = useState(false);

  useEffect(() => {
    const onChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) {
      void document.exitFullscreen();
    } else {
      void document.documentElement.requestFullscreen().catch(() => {
        /* denied by the browser; the control simply does nothing */
      });
    }
  }, []);

  return (
    <div className="pointer-events-none absolute right-4 bottom-20 z-[var(--z-map-ui)] flex flex-col items-end gap-2 lg:bottom-10">
      <div className="pointer-events-auto flex flex-col overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-panel)]">
        <IconButton
          label="Zoom in"
          tooltip="left"
          size="lg"
          disabled={!ready}
          onClick={() => controller.zoomIn()}
          className="rounded-none"
        >
          <Plus size={17} aria-hidden="true" />
        </IconButton>
        <span className="h-px bg-[var(--border)]" aria-hidden="true" />
        <IconButton
          label="Zoom out"
          tooltip="left"
          size="lg"
          disabled={!ready}
          onClick={() => controller.zoomOut()}
          className="rounded-none"
        >
          <Minus size={17} aria-hidden="true" />
        </IconButton>
      </div>

      <div className="pointer-events-auto flex flex-col overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-panel)]">
        <IconButton
          label="Reset to India view"
          tooltip="left"
          size="lg"
          disabled={!ready}
          onClick={() => controller.resetView(getInsets())}
          className="rounded-none"
        >
          <Home size={16} aria-hidden="true" />
        </IconButton>
        <span className="h-px bg-[var(--border)]" aria-hidden="true" />
        <IconButton
          label={layerPanelOpen ? "Hide layers" : "Show layers"}
          tooltip="left"
          size="lg"
          active={layerPanelOpen}
          onClick={() => setLayerPanelOpen(!layerPanelOpen)}
          className="rounded-none"
        >
          <Layers size={16} aria-hidden="true" />
        </IconButton>
        <span className="h-px bg-[var(--border)]" aria-hidden="true" />
        <IconButton
          label={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
          tooltip="left"
          size="lg"
          onClick={toggleFullscreen}
          className="rounded-none"
        >
          {isFullscreen ? (
            <Minimize2 size={15} aria-hidden="true" />
          ) : (
            <Maximize2 size={15} aria-hidden="true" />
          )}
        </IconButton>
      </div>
    </div>
  );
}
