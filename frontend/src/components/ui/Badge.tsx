import { cn } from "@/lib/cn";

/** Small category/status label. `color` accepts a raw hex from the layer registry. */
export function Badge({
  children,
  color,
  className,
  tone = "neutral",
}: {
  children: React.ReactNode;
  color?: string;
  className?: string;
  tone?: "neutral" | "warning" | "accent";
}) {
  const tones = {
    neutral: "bg-[var(--surface-sunk)] text-[var(--text-muted)]",
    warning: "bg-[var(--warning-weak)] text-[var(--warning)]",
    accent: "bg-[var(--accent-weak)] text-[var(--accent)]",
  } as const;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5",
        "text-[11px] leading-4 font-semibold uppercase tracking-[0.03em]",
        tones[tone],
        className,
      )}
    >
      {color ? (
        <span
          aria-hidden="true"
          className="h-2 w-2 shrink-0 rounded-full"
          style={{ background: color }}
        />
      ) : null}
      {children}
    </span>
  );
}
