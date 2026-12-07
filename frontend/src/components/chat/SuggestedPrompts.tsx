"use client";

import { cn } from "@/lib/cn";

/**
 * Starter questions.
 *
 * Each one exercises a different answer shape — point lookup, polygon fit,
 * category filter, relation traversal, concept — so the first thing a student
 * tries demonstrates what the product can do.
 */
const PROMPTS = [
  "Show the Western Ghats",
  "National parks in Madhya Pradesh",
  "Tributaries of the Godavari",
  "Locate the Nathu La pass",
  "Difference between a gulf and a strait",
  "Which states does the Ganga flow through?",
] as const;

export function SuggestedPrompts({
  onPick,
  className,
  limit = PROMPTS.length,
}: {
  onPick: (prompt: string) => void;
  className?: string;
  limit?: number;
}) {
  return (
    <div className={cn("flex flex-wrap gap-1.5", className)}>
      {PROMPTS.slice(0, limit).map((prompt) => (
        <button
          key={prompt}
          type="button"
          onClick={() => onPick(prompt)}
          className={cn(
            "rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5",
            "t-meta text-[var(--text-muted)]",
            "transition-colors duration-[var(--dur-fast)]",
            "hover:border-[var(--accent)] hover:bg-[var(--accent-weak)] hover:text-[var(--accent)]",
          )}
        >
          {prompt}
        </button>
      ))}
    </div>
  );
}
