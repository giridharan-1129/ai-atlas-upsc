"use client";

import { ChevronRight } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/cn";

/**
 * Collapsible section used throughout the entity panel.
 *
 * Progressive disclosure is a product requirement here: a student should see
 * the overview first and reach for facts, relations and sources only when
 * they want them.
 */
export function Disclosure({
  title,
  count,
  defaultOpen = false,
  children,
}: {
  title: string;
  count?: number;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className="border-t border-[var(--border)]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={cn(
          "flex w-full items-center gap-2 px-4 py-3 text-left",
          "transition-colors duration-[var(--dur-fast)]",
          "hover:bg-[var(--surface-sunk)]",
        )}
      >
        <ChevronRight
          size={14}
          aria-hidden="true"
          className={cn(
            "shrink-0 text-[var(--text-subtle)]",
            "transition-transform duration-[var(--dur)] ease-[var(--ease)]",
            open && "rotate-90",
          )}
        />
        <span className="t-ui flex-1 text-[var(--text)]">{title}</span>
        {typeof count === "number" ? (
          <span className="t-mono text-[var(--text-subtle)]">{count}</span>
        ) : null}
      </button>
      {open ? <div className="px-4 pb-4">{children}</div> : null}
    </div>
  );
}
