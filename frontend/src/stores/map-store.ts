"use client";

import { create } from "zustand";

type Theme = "system" | "light" | "dark";

interface MapUiState {
  /** Map lifecycle — the MapLibre object itself is NOT here (spec 5.4). */
  ready: boolean;
  error: string | null;

  selectedEntityId: string | null;
  detailsEntityId: string | null;
  hoveredEntityId: string | null;

  visibleGroups: string[];
  layerPanelOpen: boolean;

  chatExpanded: boolean;
  /** Mobile bottom-sheet detent. */
  sheetDetent: "peek" | "half" | "full";

  theme: Theme;

  setReady: (ready: boolean) => void;
  setError: (error: string | null) => void;
  setSelected: (id: string | null) => void;
  setDetails: (id: string | null) => void;
  setHovered: (id: string | null) => void;
  setVisibleGroups: (groups: string[]) => void;
  toggleGroup: (groupId: string) => void;
  setLayerPanelOpen: (open: boolean) => void;
  setChatExpanded: (open: boolean) => void;
  setSheetDetent: (detent: "peek" | "half" | "full") => void;
  setTheme: (theme: Theme) => void;
}

const THEME_KEY = "atlas-theme";

function applyTheme(theme: Theme): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (theme === "system") {
    delete root.dataset.theme;
    try {
      localStorage.removeItem(THEME_KEY);
    } catch {
      /* storage can be unavailable in private mode */
    }
    return;
  }
  root.dataset.theme = theme;
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    /* ignore */
  }
}

function readStoredTheme(): Theme {
  if (typeof document === "undefined") return "system";
  const current = document.documentElement.dataset.theme;
  return current === "light" || current === "dark" ? current : "system";
}

export const useMapStore = create<MapUiState>((set, get) => ({
  ready: false,
  error: null,
  selectedEntityId: null,
  detailsEntityId: null,
  hoveredEntityId: null,
  visibleGroups: [],
  layerPanelOpen: false,
  chatExpanded: false,
  sheetDetent: "peek",
  theme: readStoredTheme(),

  setReady: (ready) => set({ ready }),
  setError: (error) => set({ error }),
  setSelected: (id) => set({ selectedEntityId: id }),
  setDetails: (id) => set({ detailsEntityId: id }),
  setHovered: (id) => set({ hoveredEntityId: id }),

  setVisibleGroups: (groups) => set({ visibleGroups: groups }),
  toggleGroup: (groupId) => {
    const current = get().visibleGroups;
    set({
      visibleGroups: current.includes(groupId)
        ? current.filter((g) => g !== groupId)
        : [...current, groupId],
    });
  },

  setLayerPanelOpen: (open) => set({ layerPanelOpen: open }),
  setChatExpanded: (open) => set({ chatExpanded: open }),
  setSheetDetent: (detent) => set({ sheetDetent: detent }),

  setTheme: (theme) => {
    applyTheme(theme);
    set({ theme });
  },
}));
