"use client";

import { ArrowUp, Square } from "lucide-react";
import { useEffect, useRef } from "react";

import { IconButton } from "@/components/ui/IconButton";
import { cn } from "@/lib/cn";
import { useChatStore } from "@/stores/chat-store";

const MAX_CHARS = 2000;

/**
 * The input.
 *
 * Enter submits, Shift+Enter inserts a newline, Escape cancels an in-flight
 * request. The composer is never disabled while a request runs — only the
 * send button changes — so the student can keep typing (spec 4.1, 10.6).
 */
export function ChatComposer({
  onSubmit,
  autoFocus,
  placeholder = "Ask anything about Indian geography…",
}: {
  onSubmit: (text: string) => void;
  autoFocus?: boolean;
  placeholder?: string;
}) {
  const draft = useChatStore((s) => s.draft);
  const setDraft = useChatStore((s) => s.setDraft);
  const pending = useChatStore((s) => s.pending);
  const cancel = useChatStore((s) => s.cancel);

  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Grow with content up to a cap, so a long question stays visible without
  // the panel taking over the map.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(el.scrollHeight, 132)}px`;
  }, [draft]);

  const canSend = draft.trim().length > 0 && draft.length <= MAX_CHARS;

  const submit = () => {
    if (!canSend) return;
    onSubmit(draft);
  };

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className={cn(
        "flex items-end gap-2 rounded-[var(--radius-lg)] border bg-[var(--surface)] p-2",
        "border-[var(--border-strong)] transition-colors duration-[var(--dur-fast)]",
        "focus-within:border-[var(--accent)] focus-within:ring-2 focus-within:ring-[var(--accent-ring)]",
      )}
    >
      <label className="sr-only" htmlFor="atlas-composer">
        Ask a geography question
      </label>
      <textarea
        id="atlas-composer"
        ref={textareaRef}
        rows={1}
        value={draft}
        autoFocus={autoFocus}
        maxLength={MAX_CHARS}
        placeholder={placeholder}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
            return;
          }
          if (event.key === "Escape" && pending) {
            event.preventDefault();
            cancel();
          }
        }}
        className={cn(
          "t-body max-h-[132px] min-h-[24px] flex-1 resize-none bg-transparent px-1.5 py-1",
          "placeholder:text-[var(--text-subtle)] focus:outline-none",
        )}
      />

      {pending ? (
        <IconButton
          label="Stop"
          tooltip="top"
          onClick={cancel}
          className="bg-[var(--surface-sunk)]"
        >
          <Square size={13} aria-hidden="true" fill="currentColor" />
        </IconButton>
      ) : (
        <IconButton
          label="Send"
          tooltip="top"
          type="submit"
          disabled={!canSend}
          className={cn(
            canSend &&
              "bg-[var(--accent)] text-white hover:bg-[var(--accent-hover)] hover:text-white",
          )}
        >
          <ArrowUp size={16} aria-hidden="true" />
        </IconButton>
      )}
    </form>
  );
}
