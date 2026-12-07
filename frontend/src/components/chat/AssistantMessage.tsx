"use client";

import { AlertCircle, Compass, HelpCircle, RotateCw, SearchX } from "lucide-react";

import { EntityResultCard } from "@/components/chat/EntityResultCard";
import { SourceList } from "@/components/chat/SourceList";
import { Button } from "@/components/ui/Button";
import { PendingDots } from "@/components/ui/Spinner";
import { useAtlas } from "@/components/map/MapProvider";
import type { ChatResponse } from "@/features/shared/schemas";
import { cn } from "@/lib/cn";
import type { AssistantMessage as AssistantMessageModel } from "@/stores/chat-store";
import { uniqueSources } from "@/stores/chat-store";

/** Resolve a category colour from the server layer registry. */
function useGroupColor() {
  const { config } = useAtlas();
  return (entityType: string): string => {
    const layer = config?.layers.find((l) => l.entity_types.includes(entityType));
    return layer?.color ?? "var(--text-subtle)";
  };
}

function StatusNote({ response }: { response: ChatResponse }) {
  if (response.status === "not_found") {
    return (
      <p className="t-meta mt-2 inline-flex items-center gap-1.5 text-[var(--text-muted)]">
        <SearchX size={12} aria-hidden="true" />
        The map has not moved.
      </p>
    );
  }
  if (response.status === "out_of_scope") {
    return (
      <p className="t-meta mt-2 inline-flex items-center gap-1.5 text-[var(--text-muted)]">
        <Compass size={12} aria-hidden="true" />
        V1 covers current geography only.
      </p>
    );
  }
  if (response.status === "partial") {
    return (
      <p className="t-meta mt-2 inline-flex items-center gap-1.5 text-[var(--warning)]">
        <AlertCircle size={12} aria-hidden="true" />
        Partial result — see the note above.
      </p>
    );
  }
  return null;
}

export function AssistantMessage({
  message,
  onRetry,
  onSubmit,
}: {
  message: AssistantMessageModel;
  onRetry: () => void;
  onSubmit: (text: string) => void;
}) {
  const colorFor = useGroupColor();

  if (message.status === "pending") {
    return (
      <div className="flex items-center gap-2 py-1">
        <PendingDots />
        <span className="t-meta text-[var(--text-subtle)]">Searching the atlas…</span>
      </div>
    );
  }

  if (message.status === "cancelled") {
    return (
      <p className="t-meta py-1 text-[var(--text-subtle)]">Cancelled.</p>
    );
  }

  if (message.status === "error") {
    return (
      <div className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--danger-weak)] p-3">
        <p className="t-ui flex items-start gap-2 text-[var(--text)]">
          <AlertCircle
            size={15}
            aria-hidden="true"
            className="mt-0.5 shrink-0 text-[var(--danger)]"
          />
          <span>{message.error?.message}</span>
        </p>
        {message.error?.retryable ? (
          <Button size="sm" variant="secondary" className="mt-2.5" onClick={onRetry}>
            <RotateCw size={13} aria-hidden="true" />
            Try again
          </Button>
        ) : null}
      </div>
    );
  }

  const response = message.response;
  if (!response) return null;

  const sources = uniqueSources(response);
  const clarification = response.clarification;
  // In a relation answer the first entity is the subject; the rest are results.
  const listed = response.related.length > 0
    ? response.related.map((r) => r.entity)
    : response.entities.slice(response.status === "clarification_required" ? 0 : 1);

  return (
    <div>
      <p className="t-body whitespace-pre-wrap text-[var(--text)]">{response.answer}</p>

      {clarification ? (
        <div className="mt-3">
          <p className="t-meta mb-2 inline-flex items-center gap-1.5 text-[var(--text-muted)]">
            <HelpCircle size={12} aria-hidden="true" />
            {clarification.question}
          </p>
          <div className="flex flex-col gap-1.5">
            {clarification.options.map((option) => (
              <button
                key={option.entity_id}
                type="button"
                onClick={() => onSubmit(option.label)}
                className={cn(
                  "rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-left",
                  "hover:border-[var(--accent)] hover:bg-[var(--accent-weak)]",
                  "transition-colors duration-[var(--dur-fast)]",
                )}
              >
                <span className="t-ui block text-[var(--text)]">{option.label}</span>
                {option.description ? (
                  <span className="t-meta block text-[var(--text-muted)]">
                    {option.description}
                  </span>
                ) : null}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {listed.length > 0 ? (
        <div className="mt-3 flex flex-col gap-1.5">
          {listed.slice(0, 12).map((entity) => (
            <EntityResultCard
              key={entity.id}
              entity={entity}
              color={colorFor(entity.entity_type)}
            />
          ))}
          {listed.length > 12 ? (
            <p className="t-meta pt-0.5 text-[var(--text-subtle)]">
              and {listed.length - 12} more
            </p>
          ) : null}
        </div>
      ) : null}

      <StatusNote response={response} />
      <SourceList sources={sources} approximate={response.has_approximate_geometry} />
    </div>
  );
}
