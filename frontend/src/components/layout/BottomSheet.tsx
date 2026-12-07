"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/cn";

export type Detent = "peek" | "half" | "full";

/** Fraction of the viewport the sheet occupies at each detent. */
const DETENT_FRACTION: Record<Detent, number> = {
  peek: 0,
  half: 0.55,
  full: 0.88,
};

const PEEK_HEIGHT = 84;

function heightFor(detent: Detent, viewportHeight: number): number {
  if (detent === "peek") return PEEK_HEIGHT;
  return Math.round(viewportHeight * DETENT_FRACTION[detent]);
}

/**
 * Draggable bottom sheet with three detents.
 *
 * Touch handling is deliberate: the drag only starts on the grab handle and
 * header, never on the scrollable body, so flicking through a conversation
 * does not dismiss the sheet. The map keeps every pixel the sheet does not
 * cover, and gestures there are untouched (spec 2.2).
 */
export function BottomSheet({
  detent,
  onDetentChange,
  children,
  label,
}: {
  detent: Detent;
  onDetentChange: (detent: Detent) => void;
  children: React.ReactNode;
  label: string;
}) {
  const [viewportHeight, setViewportHeight] = useState(800);
  const [dragOffset, setDragOffset] = useState(0);
  const dragStart = useRef<number | null>(null);

  useEffect(() => {
    const update = () => {
      // visualViewport tracks the on-screen keyboard, which `innerHeight`
      // does not on iOS.
      setViewportHeight(window.visualViewport?.height ?? window.innerHeight);
    };
    update();
    window.addEventListener("resize", update);
    window.visualViewport?.addEventListener("resize", update);
    return () => {
      window.removeEventListener("resize", update);
      window.visualViewport?.removeEventListener("resize", update);
    };
  }, []);

  const height = heightFor(detent, viewportHeight);

  const onPointerDown = useCallback((event: React.PointerEvent) => {
    dragStart.current = event.clientY;
    (event.target as HTMLElement).setPointerCapture?.(event.pointerId);
  }, []);

  const onPointerMove = useCallback((event: React.PointerEvent) => {
    if (dragStart.current === null) return;
    setDragOffset(event.clientY - dragStart.current);
  }, []);

  const onPointerUp = useCallback(() => {
    if (dragStart.current === null) return;
    const offset = dragOffset;
    dragStart.current = null;
    setDragOffset(0);

    // A short flick moves one detent; anything less snaps back.
    const THRESHOLD = 44;
    if (offset < -THRESHOLD) {
      onDetentChange(detent === "peek" ? "half" : "full");
    } else if (offset > THRESHOLD) {
      onDetentChange(detent === "full" ? "half" : "peek");
    }
  }, [detent, dragOffset, onDetentChange]);

  const cycle = () =>
    onDetentChange(detent === "peek" ? "half" : detent === "half" ? "full" : "peek");

  return (
    <section
      aria-label={label}
      className={cn(
        "fixed inset-x-0 bottom-0 z-[var(--z-sheet)] flex flex-col",
        "rounded-t-[var(--radius-sheet)] border-t border-[var(--border)]",
        "bg-[var(--surface)] shadow-[var(--shadow-pop)]",
      )}
      style={{
        // Dragging DOWN (positive offset) shrinks the sheet; clamped to the
        // peek height and to 92% of the viewport so the map is never fully
        // covered and the sheet can never be dragged off screen.
        height: Math.min(
          viewportHeight * 0.92,
          Math.max(PEEK_HEIGHT, height - dragOffset),
        ),
        transition: dragStart.current === null ? "height var(--dur-panel) var(--ease)" : "none",
        paddingBottom: "env(safe-area-inset-bottom)",
      }}
    >
      {/* grab handle — the only drag surface */}
      <div
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        className="shrink-0 cursor-grab touch-none px-4 pt-2.5 pb-1 active:cursor-grabbing"
      >
        <button
          type="button"
          onClick={cycle}
          aria-label={
            detent === "peek" ? "Expand assistant" : detent === "half" ? "Expand further" : "Collapse assistant"
          }
          className="mx-auto block h-1 w-10 rounded-full bg-[var(--border-strong)]"
        />
      </div>

      <div className="min-h-0 flex-1 overflow-hidden">{children}</div>
    </section>
  );
}
