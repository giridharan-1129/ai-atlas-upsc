"use client";

import {
  Bookmark,
  Info,
  Layers,
  Map as MapIcon,
  Monitor,
  Moon,
  Sun,
  User,
} from "lucide-react";
import { useState } from "react";

import { IconButton } from "@/components/ui/IconButton";
import { Tooltip } from "@/components/ui/Tooltip";
import { useAtlas } from "@/components/map/MapProvider";
import { cn } from "@/lib/cn";
import { useMapStore } from "@/stores/map-store";

/**
 * Left navigation rail (desktop only).
 *
 * Bookmarks and Profile are shown disabled with a "Coming in V2" tooltip:
 * they communicate the roadmap without pretending to work. Everything else
 * on the rail performs a real action.
 */
export function NavRail() {
  const layerPanelOpen = useMapStore((s) => s.layerPanelOpen);
  const setLayerPanelOpen = useMapStore((s) => s.setLayerPanelOpen);
  const [appearanceOpen, setAppearanceOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);

  return (
    <nav
      aria-label="Primary"
      className={cn(
        "relative z-[var(--z-rail)] flex h-full w-14 shrink-0 flex-col items-center",
        "border-r border-[var(--border)] bg-[var(--surface)] py-3",
      )}
    >
      {/* brand */}
      <Tooltip label="AI Geography Atlas" side="right">
        <span
          className={cn(
            "mb-4 grid h-9 w-9 place-items-center rounded-[var(--radius)]",
            "bg-[var(--accent)] text-white",
          )}
        >
          <MapIcon size={17} aria-hidden="true" />
          <span className="sr-only">AI Geography Atlas</span>
        </span>
      </Tooltip>

      <div className="flex flex-col items-center gap-1">
        <IconButton label="Atlas" tooltip="right" active aria-current="page">
          <MapIcon size={17} aria-hidden="true" />
        </IconButton>

        <IconButton
          label={layerPanelOpen ? "Hide layers" : "Layers"}
          tooltip="right"
          active={layerPanelOpen}
          onClick={() => setLayerPanelOpen(!layerPanelOpen)}
        >
          <Layers size={17} aria-hidden="true" />
        </IconButton>

        <Tooltip label="Bookmarks" hint="Coming in V2" side="right">
          <span className="inline-flex">
            <IconButton label="Bookmarks (coming in V2)" tooltip={false} disabled>
              <Bookmark size={17} aria-hidden="true" />
            </IconButton>
          </span>
        </Tooltip>
      </div>

      <div className="mt-auto flex flex-col items-center gap-1">
        <div className="relative">
          <IconButton
            label="Appearance"
            tooltip="right"
            active={appearanceOpen}
            onClick={() => {
              setAppearanceOpen((v) => !v);
              setAboutOpen(false);
            }}
          >
            <Sun size={17} aria-hidden="true" />
          </IconButton>
          {appearanceOpen ? <AppearanceMenu onClose={() => setAppearanceOpen(false)} /> : null}
        </div>

        <div className="relative">
          <IconButton
            label="About this atlas"
            tooltip="right"
            active={aboutOpen}
            onClick={() => {
              setAboutOpen((v) => !v);
              setAppearanceOpen(false);
            }}
          >
            <Info size={17} aria-hidden="true" />
          </IconButton>
          {aboutOpen ? <AboutMenu onClose={() => setAboutOpen(false)} /> : null}
        </div>

        <Tooltip label="Profile" hint="Coming in V2 — no sign-in needed today" side="right">
          <span className="inline-flex">
            <IconButton label="Profile (coming in V2)" tooltip={false} disabled>
              <User size={17} aria-hidden="true" />
            </IconButton>
          </span>
        </Tooltip>
      </div>
    </nav>
  );
}

function Popover({
  children,
  onClose,
  label,
}: {
  children: React.ReactNode;
  onClose: () => void;
  label: string;
}) {
  return (
    <>
      {/* Click-away layer, so the popover closes without a global listener. */}
      <button
        type="button"
        aria-label="Close"
        onClick={onClose}
        className="fixed inset-0 z-[var(--z-popover)] cursor-default"
        tabIndex={-1}
      />
      <div
        role="dialog"
        aria-label={label}
        className={cn(
          "absolute bottom-0 left-full z-[var(--z-popover)] ml-2 w-60",
          "rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)]",
          "p-3 shadow-[var(--shadow-pop)] animate-fade-up",
        )}
      >
        {children}
      </div>
    </>
  );
}

function AppearanceMenu({ onClose }: { onClose: () => void }) {
  const theme = useMapStore((s) => s.theme);
  const setTheme = useMapStore((s) => s.setTheme);

  const options = [
    { value: "system", label: "System", icon: Monitor },
    { value: "light", label: "Light", icon: Sun },
    { value: "dark", label: "Dark", icon: Moon },
  ] as const;

  return (
    <Popover onClose={onClose} label="Appearance">
      <p className="t-label mb-2 text-[var(--text-muted)]">Theme</p>
      <div className="flex flex-col gap-0.5">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => setTheme(option.value)}
            aria-pressed={theme === option.value}
            className={cn(
              "flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2 py-1.5 text-left",
              theme === option.value
                ? "bg-[var(--accent-weak)] text-[var(--accent)]"
                : "hover:bg-[var(--surface-sunk)]",
            )}
          >
            <option.icon size={14} aria-hidden="true" />
            <span className="t-ui">{option.label}</span>
          </button>
        ))}
      </div>
      <p className="t-meta mt-3 border-t border-[var(--border)] pt-2 text-[var(--text-subtle)]">
        Animations follow your system&rsquo;s reduced-motion setting.
      </p>
    </Popover>
  );
}

function AboutMenu({ onClose }: { onClose: () => void }) {
  const { config } = useAtlas();
  return (
    <Popover onClose={onClose} label="About this atlas">
      <p className="t-ui mb-1.5">AI Geography Atlas</p>
      <p className="t-meta text-[var(--text-muted)]">
        A verified, source-backed atlas for competitive-exam geography. Answers come
        from a curated PostGIS catalogue — never from a model&rsquo;s memory.
      </p>
      <dl className="mt-3 space-y-1.5 border-t border-[var(--border)] pt-2">
        <div className="flex justify-between gap-2">
          <dt className="t-meta text-[var(--text-subtle)]">Dataset</dt>
          <dd className="t-mono text-[var(--text-muted)]">
            {config?.data_version ?? "—"}
          </dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="t-meta text-[var(--text-subtle)]">Layers</dt>
          <dd className="t-mono text-[var(--text-muted)]">
            {config?.layer_registry_version ?? "—"}
          </dd>
        </div>
      </dl>
      {config?.attribution ? (
        <p className="t-meta mt-3 border-t border-[var(--border)] pt-2 text-[var(--text-subtle)]">
          {config.attribution}
        </p>
      ) : null}
    </Popover>
  );
}
