"use client";

import { useQuery } from "@tanstack/react-query";
import { Info, X } from "lucide-react";

import { typeLabel } from "@/components/chat/EntityResultCard";
import { Badge } from "@/components/ui/Badge";
import { Disclosure } from "@/components/ui/Disclosure";
import { IconButton } from "@/components/ui/IconButton";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAtlas } from "@/components/map/MapProvider";
import { fetchEntity, fetchEntityRelations } from "@/features/entities/entity-api";
import { cn } from "@/lib/cn";
import { useChatStore } from "@/stores/chat-store";
import { useMapStore } from "@/stores/map-store";

const RELATION_LABEL: Record<string, string> = {
  tributary_of: "Tributary of",
  drains_into: "Drains into",
  flows_through: "Flows through",
  originates_in: "Originates in",
  located_in: "Located in",
  part_of: "Part of",
  borders: "Borders",
  passes_through: "Crosses",
  connects: "Connects",
  near: "Near",
};

/** Inverse phrasing, used when the edge points AT this entity. */
const RELATION_LABEL_INCOMING: Record<string, string> = {
  tributary_of: "Tributaries",
  drains_into: "Fed by",
  part_of: "Includes",
  passes_through: "Passes across it",
  connects: "Connected by",
};

export function EntityDetailsPanel({ className }: { className?: string }) {
  const entityId = useMapStore((s) => s.detailsEntityId);
  const setDetails = useMapStore((s) => s.setDetails);
  const { config, focusEntity } = useAtlas();
  const setDraft = useChatStore((s) => s.setDraft);

  const { data: entity, isLoading } = useQuery({
    queryKey: ["entity", entityId],
    queryFn: ({ signal }) => fetchEntity(entityId as string, signal),
    enabled: Boolean(entityId),
  });

  const { data: relations } = useQuery({
    queryKey: ["entity-relations", entityId],
    queryFn: ({ signal }) => fetchEntityRelations(entityId as string, signal),
    enabled: Boolean(entityId),
  });

  if (!entityId) return null;

  const color = config?.layers.find((l) =>
    entity ? l.entity_types.includes(entity.entity_type) : false,
  )?.color;

  const relationList = relations?.relations ?? [];

  return (
    <aside
      className={cn(
        "flex h-full min-h-0 flex-col overflow-hidden",
        "border border-[var(--border)] bg-[var(--surface)]",
        "rounded-[var(--radius-lg)] shadow-[var(--shadow-panel)]",
        className,
      )}
      aria-label="Entity details"
    >
      {/* header */}
      <div className="flex shrink-0 items-start gap-2 border-b border-[var(--border)] px-4 py-3">
        <div className="min-w-0 flex-1">
          {isLoading || !entity ? (
            <>
              <Skeleton className="h-6 w-40" />
              <Skeleton className="mt-2 h-4 w-24" />
            </>
          ) : (
            <>
              <h2 className="t-display truncate text-[var(--text)]">{entity.name}</h2>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                <Badge color={color}>{typeLabel(entity.entity_type)}</Badge>
                {entity.admin_regions.length > 0 ? (
                  <span className="t-meta text-[var(--text-muted)]">
                    {entity.admin_regions.slice(0, 3).join(", ")}
                    {entity.admin_regions.length > 3
                      ? ` +${entity.admin_regions.length - 3}`
                      : ""}
                  </span>
                ) : null}
              </div>
            </>
          )}
        </div>
        <IconButton
          label="Close details"
          size="sm"
          tooltip="left"
          onClick={() => setDetails(null)}
        >
          <X size={15} aria-hidden="true" />
        </IconButton>
      </div>

      {/* body */}
      <div className="scroll-area min-h-0 flex-1">
        {entity?.summary ? (
          <p className="t-body px-4 py-3 text-[var(--text)]">{entity.summary}</p>
        ) : null}

        {entity?.geometry.is_approximate ? (
          <p className="mx-4 mb-3 flex items-start gap-2 rounded-[var(--radius)] bg-[var(--warning-weak)] px-3 py-2">
            <Info
              size={13}
              aria-hidden="true"
              className="mt-0.5 shrink-0 text-[var(--warning)]"
            />
            <span className="t-meta text-[var(--text-muted)]">
              The shape drawn on the map is an approximate development geometry,
              not a surveyed boundary.
            </span>
          </p>
        ) : null}

        {/* Facts — only rendered when there are any (spec 4.2). */}
        {entity && entity.facts.length > 0 ? (
          <Disclosure title="Key facts" count={entity.facts.length} defaultOpen>
            <dl className="space-y-2">
              {entity.facts.map((fact) => (
                <div key={fact.key} className="flex gap-3">
                  <dt className="t-meta w-28 shrink-0 text-[var(--text-muted)]">
                    {fact.label}
                  </dt>
                  <dd className="t-meta min-w-0 flex-1 text-[var(--text)]">
                    {fact.value}
                    {fact.unit ? ` ${fact.unit}` : ""}
                  </dd>
                </div>
              ))}
            </dl>
          </Disclosure>
        ) : null}

        {relationList.length > 0 ? (
          <Disclosure title="Related features" count={relationList.length}>
            <ul className="space-y-1">
              {relationList.map((relation) => {
                const label =
                  relation.direction === "incoming"
                    ? (RELATION_LABEL_INCOMING[relation.relation_type] ??
                      RELATION_LABEL[relation.relation_type] ??
                      relation.relation_type)
                    : (RELATION_LABEL[relation.relation_type] ?? relation.relation_type);
                return (
                  <li key={`${relation.relation_type}-${relation.entity.id}`}>
                    <button
                      type="button"
                      onClick={() => focusEntity(relation.entity.id, { force: true })}
                      className={cn(
                        "flex w-full items-baseline gap-2 rounded-[var(--radius-sm)] px-2 py-1.5 text-left",
                        "hover:bg-[var(--surface-sunk)]",
                      )}
                    >
                      <span className="t-meta w-24 shrink-0 text-[var(--text-subtle)]">
                        {label}
                      </span>
                      <span className="t-ui min-w-0 flex-1 truncate text-[var(--text)]">
                        {relation.entity.name}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
            {relations?.coverage_is_partial ? (
              <p className="t-meta mt-2 text-[var(--text-subtle)]">
                Recorded relationships only — the catalogue may be incomplete.
              </p>
            ) : null}
          </Disclosure>
        ) : null}

        {entity && entity.aliases.length > 1 ? (
          <Disclosure title="Also known as" count={entity.aliases.length}>
            <p className="t-meta text-[var(--text-muted)]">{entity.aliases.join(" · ")}</p>
          </Disclosure>
        ) : null}

        {entity && entity.sources.length > 0 ? (
          <Disclosure title="Sources" count={entity.sources.length}>
            <ul className="space-y-2">
              {entity.sources.map((source) => (
                <li key={source.id}>
                  {source.url ? (
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="t-meta text-[var(--text-muted)] hover:text-[var(--text)] hover:underline"
                    >
                      {source.title}
                    </a>
                  ) : (
                    <span className="t-meta text-[var(--text-muted)]">{source.title}</span>
                  )}
                  {source.licence ? (
                    <span className="t-meta block text-[var(--text-subtle)]">
                      Licence: {source.licence}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </Disclosure>
        ) : null}

        {entity ? (
          <p className="t-mono px-4 py-3 text-[var(--text-subtle)]">
            {entity.data_version}
          </p>
        ) : null}
      </div>

      {/* contextual follow-up */}
      {entity ? (
        <div className="shrink-0 border-t border-[var(--border)] p-3">
          <button
            type="button"
            onClick={() => {
              setDraft(`Tell me more about the ${entity.name}`);
              document.getElementById("atlas-composer")?.focus();
            }}
            className={cn(
              "w-full rounded-[var(--radius)] border border-dashed border-[var(--border-strong)]",
              "px-3 py-2 text-left t-meta text-[var(--text-muted)]",
              "hover:border-[var(--accent)] hover:text-[var(--accent)]",
              "transition-colors duration-[var(--dur-fast)]",
            )}
          >
            Ask about {entity.name}…
          </button>
        </div>
      ) : null}
    </aside>
  );
}
