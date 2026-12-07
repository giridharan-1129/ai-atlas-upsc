"use client";

import { Layers, Map as MapIcon, MessageSquare } from "lucide-react";
import { useEffect } from "react";

import { ChatPanel } from "@/components/chat/ChatPanel";
import { EntityDetailsPanel } from "@/components/geography/EntityDetailsPanel";
import { BottomSheet } from "@/components/layout/BottomSheet";
import { LayerControl } from "@/components/map/LayerControl";
import { MapCanvas } from "@/components/map/MapCanvas";
import { MapControls } from "@/components/map/MapControls";
import { MapProvider, useAtlas } from "@/components/map/MapProvider";
import { NavRail } from "@/components/navigation/NavRail";
import { IconButton } from "@/components/ui/IconButton";
import { useIsDesktop } from "@/hooks/useMediaQuery";
import { cn } from "@/lib/cn";
import { useChatStore } from "@/stores/chat-store";
import { useMapStore } from "@/stores/map-store";

export function AtlasWorkspace() {
  return (
    <MapProvider>
      <WorkspaceLayout />
    </MapProvider>
  );
}

function WorkspaceLayout() {
  const isDesktop = useIsDesktop();

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[var(--bg)]">
      {isDesktop ? <NavRail /> : null}

      <main className="relative min-w-0 flex-1">
        {/* The map is mounted exactly once, outside every conditional branch,
            so switching breakpoints or opening panels never re-creates it. */}
        <MapCanvas />

        <MapControls />
        <LayerControl />

        {isDesktop ? <DesktopPanels /> : <MobilePanels />}
      </main>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* desktop                                                                     */
/* -------------------------------------------------------------------------- */

function DesktopPanels() {
  const detailsId = useMapStore((s) => s.detailsEntityId);
  const chatExpanded = useMapStore((s) => s.chatExpanded);
  const setChatExpanded = useMapStore((s) => s.setChatExpanded);
  const messages = useChatStore((s) => s.messages);

  // The panel opens itself on the first question, so the empty state stays
  // compact and the map is unobstructed at first load.
  useEffect(() => {
    if (messages.length > 0) setChatExpanded(true);
  }, [messages.length, setChatExpanded]);

  return (
    <>
      <div
        className={cn(
          "pointer-events-auto absolute top-4 bottom-4 left-4 z-[var(--z-panel)] flex w-[380px] flex-col",
          "overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border)]",
          "bg-[var(--surface)] shadow-[var(--shadow-panel)]",
          "transition-[max-height] duration-[var(--dur-panel)] ease-[var(--ease)]",
          chatExpanded ? "max-h-none" : "max-h-[260px]",
        )}
      >
        <ChatPanel
          variant="desktop"
          onCollapse={chatExpanded ? () => setChatExpanded(false) : undefined}
        />
      </div>

      {detailsId ? (
        <div className="pointer-events-auto absolute top-4 right-4 bottom-4 z-[var(--z-panel)] w-[360px] animate-fade-up">
          <EntityDetailsPanel className="h-full" />
        </div>
      ) : null}
    </>
  );
}

/* -------------------------------------------------------------------------- */
/* mobile                                                                      */
/* -------------------------------------------------------------------------- */

function MobilePanels() {
  const detent = useMapStore((s) => s.sheetDetent);
  const setDetent = useMapStore((s) => s.setSheetDetent);
  const detailsId = useMapStore((s) => s.detailsEntityId);
  const setDetails = useMapStore((s) => s.setDetails);
  const layerPanelOpen = useMapStore((s) => s.layerPanelOpen);
  const setLayerPanelOpen = useMapStore((s) => s.setLayerPanelOpen);
  const messages = useChatStore((s) => s.messages);
  const { config } = useAtlas();

  // Raise the sheet when an answer arrives so the student sees it without
  // having to drag.
  useEffect(() => {
    if (messages.length > 0 && detent === "peek") setDetent("half");
    // Intentionally keyed on message count only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.length]);

  return (
    <>
      {/* compact top bar */}
      <header
        className={cn(
          "absolute inset-x-0 top-0 z-[var(--z-map-ui)] flex items-center gap-2 px-3 py-2.5",
          "border-b border-[var(--border)] bg-[color-mix(in_srgb,var(--surface)_92%,transparent)]",
          "backdrop-blur-sm",
        )}
        style={{ paddingTop: "max(10px, env(safe-area-inset-top))" }}
      >
        <span className="grid h-7 w-7 place-items-center rounded-[var(--radius-sm)] bg-[var(--accent)] text-white">
          <MapIcon size={14} aria-hidden="true" />
        </span>
        <span className="t-ui flex-1 truncate">Geography Atlas</span>
        <IconButton
          label="Layers"
          tooltip={false}
          active={layerPanelOpen}
          onClick={() => setLayerPanelOpen(!layerPanelOpen)}
        >
          <Layers size={16} aria-hidden="true" />
        </IconButton>
      </header>

      {/* entity details take over the sheet slot when open */}
      {detailsId ? (
        <div
          className="fixed inset-x-0 bottom-0 z-[var(--z-sheet)] h-[78dvh] animate-fade-up"
          style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
        >
          <EntityDetailsPanel className="h-full rounded-b-none" />
        </div>
      ) : (
        <BottomSheet detent={detent} onDetentChange={setDetent} label="Geography assistant">
          <ChatPanel variant="sheet" />
        </BottomSheet>
      )}

      {/* attribution has to stay visible for licence compliance */}
      {config?.attribution && !detailsId ? (
        <p
          className="t-meta pointer-events-none absolute right-2 z-[var(--z-map-ui)] text-[10px] text-[var(--text-subtle)]"
          style={{ bottom: "calc(84px + env(safe-area-inset-bottom) + 4px)" }}
        >
          {config.attribution}
        </p>
      ) : null}

      <button
        type="button"
        onClick={() => {
          setDetails(null);
          setDetent("half");
        }}
        className={cn(
          "sr-only focus:not-sr-only focus:absolute focus:top-16 focus:left-3 focus:z-[var(--z-popover)]",
          "focus:rounded-[var(--radius)] focus:bg-[var(--surface)] focus:px-3 focus:py-2",
        )}
      >
        <MessageSquare size={14} aria-hidden="true" className="mr-1 inline" />
        Back to the assistant
      </button>
    </>
  );
}
