"use client";

import { cloneElement, useId, useRef, useState } from "react";

import { cn } from "@/lib/cn";

type Side = "top" | "right" | "bottom" | "left";

const SIDE_CLASS: Record<Side, string> = {
  top: "bottom-full left-1/2 -translate-x-1/2 mb-2",
  right: "left-full top-1/2 -translate-y-1/2 ml-2",
  bottom: "top-full left-1/2 -translate-x-1/2 mt-2",
  left: "right-full top-1/2 -translate-y-1/2 mr-2",
};

interface TooltipProps {
  label: string;
  side?: Side;
  /** Extra line shown under the label, e.g. a keyboard shortcut or caveat. */
  hint?: string;
  children: React.ReactElement<{
    onMouseEnter?: (e: React.MouseEvent) => void;
    onMouseLeave?: (e: React.MouseEvent) => void;
    onFocus?: (e: React.FocusEvent) => void;
    onBlur?: (e: React.FocusEvent) => void;
    "aria-describedby"?: string;
  }>;
}

/**
 * Lightweight tooltip.
 *
 * Opens on hover AND on keyboard focus, so icon-only controls are discoverable
 * without a pointer (spec 13). It is purely supplementary: every trigger also
 * carries an aria-label, so a screen reader never depends on this.
 */
export function Tooltip({ label, side = "top", hint, children }: TooltipProps) {
  const [open, setOpen] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const id = useId();

  const show = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setOpen(true), 260);
  };
  const hide = () => {
    if (timer.current) clearTimeout(timer.current);
    setOpen(false);
  };

  return (
    <span className="relative inline-flex">
      {cloneElement(children, {
        onMouseEnter: show,
        onMouseLeave: hide,
        onFocus: () => setOpen(true),
        onBlur: hide,
        "aria-describedby": open ? id : undefined,
      })}
      {open ? (
        <span
          id={id}
          role="tooltip"
          className={cn(
            "pointer-events-none absolute z-[var(--z-popover)] w-max max-w-[220px]",
            "rounded-[var(--radius-sm)] px-2 py-1.5",
            "bg-[var(--text)] text-[var(--text-inverse)]",
            "shadow-[var(--shadow-pop)]",
            "animate-fade-up",
            SIDE_CLASS[side],
          )}
        >
          <span className="block text-[12px] leading-4 font-medium">{label}</span>
          {hint ? (
            <span className="mt-0.5 block text-[11px] leading-4 opacity-70">{hint}</span>
          ) : null}
        </span>
      ) : null}
    </span>
  );
}
