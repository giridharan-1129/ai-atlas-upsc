"use client";

import dynamic from "next/dynamic";

/**
 * Client boundary for the map workspace.
 *
 * MapLibre touches `window` at module scope, so the workspace must not be
 * server-rendered. Next 15 only permits `ssr: false` inside a Client
 * Component, which is the entire reason this thin wrapper exists.
 *
 * The skeleton below is real layout, not a spinner: it reserves the rail,
 * panel and canvas geometry so there is no layout shift when the map chunk
 * finishes downloading (spec 10.2).
 */
const AtlasWorkspace = dynamic(
  () => import("@/components/layout/AtlasWorkspace").then((m) => m.AtlasWorkspace),
  {
    ssr: false,
    loading: () => <WorkspaceSkeleton />,
  },
);

export function AtlasClient() {
  return <AtlasWorkspace />;
}

function WorkspaceSkeleton() {
  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[var(--bg)]">
      <div className="hidden w-14 shrink-0 border-r border-[var(--border)] bg-[var(--surface)] lg:block" />
      <div className="relative flex-1 bg-[var(--surface-sunk)]">
        <div className="absolute top-4 bottom-4 left-4 hidden w-[380px] rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] lg:block" />
        <span className="t-meta absolute bottom-6 left-1/2 -translate-x-1/2 rounded-full bg-[var(--surface)] px-3 py-1.5 text-[var(--text-muted)]">
          Loading atlas…
        </span>
      </div>
    </div>
  );
}
