"use client";

import { MapPin } from "lucide-react";

import { useAtlas } from "@/components/map/MapProvider";
import type { EntitySummary } from "@/features/shared/schemas";
import { cn } from "@/lib/cn";
import { useMapStore } from "@/stores/map-store";

const TYPE_LABEL: Record<string, string> = {
  national_park: "National park",
  tiger_reserve: "Tiger reserve",
  wildlife_sanctuary: "Sanctuary",
  biosphere_reserve: "Biosphere reserve",
  ramsar_site: "Ramsar site",
  mountain_range: "Range",
  river_basin: "Basin",
  union_territory: "Union territory",
};

export function typeLabel(entityType: string): string {
  return (
    TYPE_LABEL[entityType] ??
    entityType.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())
  );
}

/** Compact, clickable entity chip shown inside an assistant answer. */
export function EntityResultCard({
  entity,
  color,
}: {
  entity: EntitySummary;
  color?: string;
}) {
  const { focusEntity } = useAtlas();
  const selectedId = useMapStore((s) => s.selectedEntityId);
  const isSelected = selectedId === entity.id;
  const mappable = entity.camera !== null && entity.camera !== undefined;

  return (
    <button
      type="button"
      onClick={() => focusEntity(entity.id, { force: true })}
      aria-current={isSelected ? "true" : undefined}
      className={cn(
        "group flex w-full items-start gap-2.5 rounded-[var(--radius)] border px-3 py-2.5 text-left",
        "transition-colors duration-[var(--dur-fast)]",
        isSelected
          ? "border-[var(--accent)] bg-[var(--accent-weak)]"
          : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-sunk)]",
      )}
    >
      <span
        aria-hidden="true"
        className="mt-[5px] h-2.5 w-2.5 shrink-0 rounded-full"
        style={{ background: color ?? "var(--text-subtle)" }}
      />
      <span className="min-w-0 flex-1">
        <span className="t-ui block truncate text-[var(--text)]">{entity.name}</span>
        <span className="t-meta mt-0.5 block truncate text-[var(--text-muted)]">
          {typeLabel(entity.entity_type)}
          {entity.admin_regions.length > 0
            ? ` · ${entity.admin_regions.slice(0, 2).join(", ")}`
            : ""}
        </span>
      </span>
      {mappable ? (
        <MapPin
          size={13}
          aria-hidden="true"
          className="mt-1 shrink-0 text-[var(--text-subtle)] opacity-0 transition-opacity group-hover:opacity-100"
        />
      ) : null}
    </button>
  );
}
