import { cn } from "@/lib/cn";

export function Skeleton({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "block rounded-[var(--radius-sm)] bg-[var(--surface-sunk)]",
        "animate-pulse",
        className,
      )}
    />
  );
}
