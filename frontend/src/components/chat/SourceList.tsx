"use client";

import { ExternalLink } from "lucide-react";
import { useState } from "react";

import type { Source } from "@/features/shared/schemas";

/**
 * Source attribution.
 *
 * Collapsed by default so answers stay readable, but always present: every
 * factual claim in this product is supposed to trace back to a record
 * (spec 11.2).
 */
export function SourceList({
  sources,
  approximate,
}: {
  sources: Source[];
  approximate?: boolean;
}) {
  const [open, setOpen] = useState(false);
  if (sources.length === 0 && !approximate) return null;

  return (
    <div className="mt-2.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {sources.length > 0 ? (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="t-meta text-[var(--text-subtle)] underline decoration-dotted underline-offset-2 hover:text-[var(--text-muted)]"
          >
            {sources.length} {sources.length === 1 ? "source" : "sources"}
          </button>
        ) : null}

        {approximate ? (
          <span className="t-meta text-[var(--warning)]">
            · outline is approximate
          </span>
        ) : null}
      </div>

      {open ? (
        <ul className="mt-2 space-y-1.5 border-l-2 border-[var(--border)] pl-3">
          {sources.map((source) => (
            <li key={source.id} className="t-meta text-[var(--text-muted)]">
              {source.url ? (
                <a
                  href={source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-start gap-1 hover:text-[var(--text)] hover:underline"
                >
                  <span>{source.title}</span>
                  <ExternalLink size={11} aria-hidden="true" className="mt-0.5 shrink-0" />
                </a>
              ) : (
                <span>{source.title}</span>
              )}
              {source.publisher ? (
                <span className="block text-[var(--text-subtle)]">{source.publisher}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
