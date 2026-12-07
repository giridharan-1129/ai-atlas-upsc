"use client";

import { X } from "lucide-react";

import { IconButton } from "@/components/ui/IconButton";
import { useAtlas } from "@/components/map/MapProvider";
import { useMapStore } from "@/stores/map-store";
import { cn } from "@/lib/cn";

/**
 * Category visibility.
 *
 * Toggling writes a filter on existing layers rather than adding or removing
 * them, so the map never reloads and feature-state survives (spec 6.3).
 */
export function LayerControl() {
  const { config } = useAtlas();
  const open = useMapStore((s) => s.layerPanelOpen);
  const setOpen = useMapStore((s) => s.setLayerPanelOpen);
  const visibleGroups = useMapStore((s) => s.visibleGroups);
  const toggleGroup = useMapStore((s) => s.toggleGroup);
  const setVisibleGroups = useMapStore((s) => s.setVisibleGroups);

  if (!open || !config) return null;

  const allIds = config.layers.map((l) => l.id);
  const allOn = visibleGroups.length === allIds.length;

  return (
    <div
      className={cn(
        "pointer-events-auto absolute right-4 bottom-20 z-[var(--z-panel)] w-[260px] lg:bottom-10 lg:right-[72px]",
        "rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)]",
        "shadow-[var(--shadow-pop)] animate-fade-up",
      )}
      role="group"
      aria-label="Map layers"
    >
      <div className="flex items-center justify-between border-b border-[var(--border)] px-3 py-2.5">
        <span className="t-label text-[var(--text-muted)]">Layers</span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setVisibleGroups(allOn ? [] : allIds)}
            className="t-meta rounded-[var(--radius-sm)] px-2 py-1 text-[var(--accent)] hover:bg-[var(--accent-weak)]"
          >
            {allOn ? "Hide all" : "Show all"}
          </button>
          <IconButton label="Close layers" size="sm" tooltip={false} onClick={() => setOpen(false)}>
            <X size={14} aria-hidden="true" />
          </IconButton>
        </div>
      </div>

      <ul className="max-h-[50vh] scroll-area p-1.5">
        {config.layers.map((layer) => {
          const checked = visibleGroups.includes(layer.id);
          return (
            <li key={layer.id}>
              <label
                className={cn(
                  "flex cursor-pointer items-center gap-2.5 rounded-[var(--radius-sm)] px-2 py-2",
                  "hover:bg-[var(--surface-sunk)]",
                )}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggleGroup(layer.id)}
                  className="h-4 w-4 shrink-0 accent-[var(--accent)]"
                />
                <span
                  aria-hidden="true"
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ background: layer.color, opacity: checked ? 1 : 0.3 }}
                />
                <span
                  className={cn(
                    "t-ui min-w-0 flex-1 truncate",
                    !checked && "text-[var(--text-subtle)]",
                  )}
                >
                  {layer.label}
                </span>
              </label>
            </li>
          );
        })}
      </ul>

      <p className="t-meta border-t border-[var(--border)] px-3 py-2 text-[var(--text-subtle)]">
        Dataset <span className="t-mono">{config.data_version}</span>
      </p>
    </div>
  );
}
