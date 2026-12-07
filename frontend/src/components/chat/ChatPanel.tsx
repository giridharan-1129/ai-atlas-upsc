"use client";

import { ChevronDown, Globe2, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef } from "react";

import { AssistantMessage } from "@/components/chat/AssistantMessage";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { SuggestedPrompts } from "@/components/chat/SuggestedPrompts";
import { IconButton } from "@/components/ui/IconButton";
import { useAtlas } from "@/components/map/MapProvider";
import { cn } from "@/lib/cn";
import { useChatStore } from "@/stores/chat-store";

/**
 * Conversation surface.
 *
 * Shared by the desktop floating panel and the mobile bottom sheet; only the
 * chrome around it differs, so the conversation never re-mounts when the
 * viewport crosses a breakpoint.
 */
export function ChatPanel({
  variant = "desktop",
  onCollapse,
}: {
  variant?: "desktop" | "sheet";
  onCollapse?: () => void;
}) {
  const { applyChatResponse } = useAtlas();
  const messages = useChatStore((s) => s.messages);
  const submit = useChatStore((s) => s.submit);
  const retryLast = useChatStore((s) => s.retryLast);
  const reset = useChatStore((s) => s.reset);
  const setDraft = useChatStore((s) => s.setDraft);

  const scrollRef = useRef<HTMLDivElement>(null);
  const isEmpty = messages.length === 0;

  const handleSubmit = useCallback(
    (text: string) => {
      submit(text, applyChatResponse);
    },
    [submit, applyChatResponse],
  );

  const handlePrompt = useCallback(
    (prompt: string) => {
      setDraft(prompt);
      handleSubmit(prompt);
    },
    [handleSubmit, setDraft],
  );

  // Keep the newest exchange in view without yanking the map.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* header */}
      <div className="flex shrink-0 items-center gap-2 px-3 py-2">
        <Globe2 size={15} aria-hidden="true" className="text-[var(--accent)]" />
        <span className="t-label flex-1 text-[var(--text-muted)]">Geography assistant</span>
        {!isEmpty ? (
          <IconButton label="Clear conversation" size="sm" tooltip="bottom" onClick={reset}>
            <RotateCcw size={13} aria-hidden="true" />
          </IconButton>
        ) : null}
        {variant === "desktop" && onCollapse ? (
          <IconButton label="Collapse panel" size="sm" tooltip="bottom" onClick={onCollapse}>
            <ChevronDown size={14} aria-hidden="true" />
          </IconButton>
        ) : null}
      </div>

      {/* conversation */}
      <div
        ref={scrollRef}
        className="scroll-area min-h-0 flex-1 px-3"
        role="log"
        aria-live="polite"
        aria-label="Conversation"
      >
        {isEmpty ? (
          <div className="pb-3">
            <p className="t-body text-[var(--text-muted)]">
              Ask about rivers, mountain ranges, national parks, passes, lakes and
              straits — the answer appears here and on the map.
            </p>
            <SuggestedPrompts className="mt-3" onPick={handlePrompt} />
          </div>
        ) : (
          <ol className="flex flex-col gap-4 pb-3">
            {messages.map((message) => (
              <li key={message.id}>
                {message.kind === "user" ? (
                  <div className="flex justify-end">
                    <p
                      className={cn(
                        "t-body max-w-[85%] rounded-[var(--radius-lg)] rounded-br-[var(--radius-sm)]",
                        "bg-[var(--surface-sunk)] px-3 py-2 text-[var(--text)]",
                      )}
                    >
                      {message.text}
                    </p>
                  </div>
                ) : (
                  <AssistantMessage
                    message={message}
                    onRetry={() => retryLast(applyChatResponse)}
                    onSubmit={handlePrompt}
                  />
                )}
              </li>
            ))}
          </ol>
        )}
      </div>

      {/* composer */}
      <div className="shrink-0 p-3 pt-2">
        <ChatComposer onSubmit={handleSubmit} autoFocus={variant === "desktop"} />
        {!isEmpty ? (
          <SuggestedPrompts className="mt-2" onPick={handlePrompt} limit={3} />
        ) : null}
      </div>
    </div>
  );
}
