import { apiClient } from "@/lib/api-client";
import { chatResponseSchema, type ChatResponse } from "@/features/shared/schemas";

export interface ChatRequestPayload {
  request_id: string;
  conversation_id?: string | null;
  message: string;
  context_entity_ids: string[];
  locale?: string;
}

export function postChat(
  payload: ChatRequestPayload,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  return apiClient.post("/chat", chatResponseSchema, payload, {
    signal,
    requestId: payload.request_id,
    // The deterministic path answers in tens of milliseconds; the AI path is
    // allowed longer but must still be bounded.
    timeoutMs: 25_000,
  });
}
