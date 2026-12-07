"use client";

import { create } from "zustand";

import { postChat } from "@/features/chat/chat-api";
import type {
  ChatResponse,
  EntitySummary,
  MapAction,
  Source,
} from "@/features/shared/schemas";
import { ApiError } from "@/lib/api-client";
import { newRequestId } from "@/lib/request-id";

export type MessageStatus = "pending" | "complete" | "error" | "cancelled";

export interface UserMessage {
  kind: "user";
  id: string;
  text: string;
  sequence: number;
}

export interface AssistantMessage {
  kind: "assistant";
  id: string;
  sequence: number;
  status: MessageStatus;
  response: ChatResponse | null;
  error: { message: string; retryable: boolean } | null;
}

export type ChatMessage = UserMessage | AssistantMessage;

interface ChatState {
  messages: ChatMessage[];
  conversationId: string | null;
  /** Monotonic counter; only the latest response may update the UI or map. */
  sequence: number;
  pending: boolean;
  /** Preserved so a failed request does not lose what the student typed. */
  draft: string;

  /** Bounded canonical context sent with follow-ups, NOT a transcript. */
  contextEntityIds: string[];

  submit: (text: string, onResult: (r: ChatResponse, sequence: number) => void) => void;
  retryLast: (onResult: (r: ChatResponse, sequence: number) => void) => void;
  cancel: () => void;
  setDraft: (value: string) => void;
  setContextEntity: (entityId: string | null) => void;
  reset: () => void;
}

/** Spec 9.2 caps context at 8 ids; keep the most recent few. */
const MAX_CONTEXT_IDS = 4;

let inFlight: AbortController | null = null;

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [],
  conversationId: null,
  sequence: 0,
  pending: false,
  draft: "",
  contextEntityIds: [],

  setDraft: (value) => set({ draft: value }),

  setContextEntity: (entityId) => {
    if (!entityId) return;
    const existing = get().contextEntityIds.filter((id) => id !== entityId);
    set({ contextEntityIds: [entityId, ...existing].slice(0, MAX_CONTEXT_IDS) });
  },

  cancel: () => {
    inFlight?.abort();
    inFlight = null;
    set((state) => ({
      pending: false,
      messages: state.messages.map((m) =>
        m.kind === "assistant" && m.status === "pending"
          ? { ...m, status: "cancelled" as const }
          : m,
      ),
    }));
  },

  submit: (text, onResult) => {
    const trimmed = text.trim();
    if (!trimmed) return;

    // Supersede any request still running. The backend may finish it anyway;
    // the sequence check below guarantees we ignore the result (spec 3.9).
    inFlight?.abort();
    const controller = new AbortController();
    inFlight = controller;

    const sequence = get().sequence + 1;
    const requestId = newRequestId();

    const userMessage: UserMessage = {
      kind: "user",
      id: `u-${requestId}`,
      text: trimmed,
      sequence,
    };
    const assistantMessage: AssistantMessage = {
      kind: "assistant",
      id: `a-${requestId}`,
      sequence,
      status: "pending",
      response: null,
      error: null,
    };

    set((state) => ({
      sequence,
      pending: true,
      draft: "",
      // Drop any earlier still-pending assistant slot so the panel never shows
      // two spinners at once.
      messages: [
        ...state.messages.filter(
          (m) => !(m.kind === "assistant" && m.status === "pending"),
        ),
        userMessage,
        assistantMessage,
      ],
    }));

    postChat(
      {
        request_id: requestId,
        conversation_id: get().conversationId,
        message: trimmed,
        context_entity_ids: get().contextEntityIds,
        locale: "en-IN",
      },
      controller.signal,
    )
      .then((response) => {
        // THE stale-response guard. A slower earlier request that resolves
        // after a newer one must not touch the UI or the camera.
        if (sequence < get().sequence) return;

        set((state) => ({
          pending: false,
          conversationId: response.conversation_id ?? state.conversationId,
          messages: state.messages.map((m) =>
            m.id === assistantMessage.id
              ? { ...m, status: "complete" as const, response }
              : m,
          ),
        }));

        // Remember what the answer was about, so "its tributaries" resolves.
        const primary = response.entities[0];
        if (primary && response.status === "resolved") {
          get().setContextEntity(primary.id);
        }

        onResult(response, sequence);
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.isAborted) return;
        if (sequence < get().sequence) return;

        const apiError = error instanceof ApiError ? error : null;
        set((state) => ({
          pending: false,
          // Restore the draft so a failed send is not lost (spec 4.1).
          draft: trimmed,
          messages: state.messages.map((m) =>
            m.id === assistantMessage.id
              ? {
                  ...m,
                  status: "error" as const,
                  error: {
                    message:
                      apiError?.message ??
                      "Something went wrong. Please try again.",
                    retryable: apiError?.retryable ?? true,
                  },
                }
              : m,
          ),
        }));
      })
      .finally(() => {
        if (inFlight === controller) inFlight = null;
      });
  },

  retryLast: (onResult) => {
    const { messages, draft } = get();
    const lastUser = [...messages].reverse().find((m) => m.kind === "user") as
      | UserMessage
      | undefined;
    const text = draft || lastUser?.text;
    if (text) get().submit(text, onResult);
  },

  reset: () => {
    inFlight?.abort();
    inFlight = null;
    set({
      messages: [],
      conversationId: null,
      sequence: 0,
      pending: false,
      draft: "",
      contextEntityIds: [],
    });
  },
}));

/* -------------------------------------------------------------------------- */
/* derivations                                                                 */
/* -------------------------------------------------------------------------- */

/** All entities referenced by a response, indexed for action execution. */
export function entityIndex(response: ChatResponse): Map<string, EntitySummary> {
  const index = new Map<string, EntitySummary>();
  for (const entity of response.entities) index.set(entity.id, entity);
  for (const related of response.related) index.set(related.entity.id, related.entity);
  return index;
}

/** Split highlight actions into primary / secondary id sets for styling. */
export function emphasisFromActions(actions: MapAction[]): {
  primary: string[];
  secondary: string[];
} {
  const primary: string[] = [];
  const secondary: string[] = [];
  for (const action of actions) {
    if (action.type !== "highlight_entities") continue;
    (action.emphasis === "secondary" ? secondary : primary).push(...action.entity_ids);
  }
  // A feature named as both is primary.
  const primarySet = new Set(primary);
  return { primary, secondary: secondary.filter((id) => !primarySet.has(id)) };
}

export function uniqueSources(response: ChatResponse): Source[] {
  const seen = new Set<string>();
  return response.sources.filter((s) => (seen.has(s.id) ? false : seen.add(s.id)));
}
