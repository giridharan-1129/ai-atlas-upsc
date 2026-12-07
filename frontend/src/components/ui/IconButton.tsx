"use client";

import { forwardRef } from "react";

import { cn } from "@/lib/cn";
import { Tooltip } from "@/components/ui/Tooltip";

type Size = "sm" | "md" | "lg";

const SIZES: Record<Size, string> = {
  // 44px on `lg` meets the touch-target guidance for mobile controls.
  sm: "h-8 w-8 rounded-[var(--radius-sm)]",
  md: "h-9 w-9 rounded-[var(--radius-sm)]",
  lg: "h-11 w-11 rounded-[var(--radius)]",
};

export interface IconButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** Required: icon-only controls carry no text, so this IS the label. */
  label: string;
  size?: Size;
  active?: boolean;
  /** Tooltip side; omit `tooltip={false}` to suppress entirely. */
  tooltip?: boolean | "top" | "right" | "bottom" | "left";
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(
  function IconButton(
    { className, label, size = "md", active, tooltip = "top", children, ...props },
    ref,
  ) {
    const button = (
      <button
        ref={ref}
        type="button"
        aria-label={label}
        aria-pressed={active ?? undefined}
        className={cn(
          "inline-flex items-center justify-center shrink-0",
          "text-[var(--text-muted)] hover:text-[var(--text)]",
          "hover:bg-[var(--surface-sunk)]",
          "transition-colors duration-[var(--dur-fast)] ease-[var(--ease)]",
          "disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent",
          active && "bg-[var(--accent-weak)] text-[var(--accent)] hover:bg-[var(--accent-weak)]",
          SIZES[size],
          className,
        )}
        {...props}
      >
        {children}
      </button>
    );

    if (tooltip === false) return button;
    return (
      <Tooltip label={label} side={tooltip === true ? "top" : tooltip}>
        {button}
      </Tooltip>
    );
  },
);
