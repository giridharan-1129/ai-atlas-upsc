/**
 * The single place the browser talks to the API.
 *
 * Centralising this gives us one implementation of: request ids, timeouts,
 * cancellation, error normalisation and - most importantly - runtime response
 * validation. Nothing in the app should call `fetch` directly (spec 5.5).
 */

import { z } from "zod";

import { env } from "@/lib/env";
import { newRequestId } from "@/lib/request-id";
import { errorResponseSchema } from "@/features/shared/schemas";

export const REQUEST_ID_HEADER = "X-Request-Id";

/** Normalised failure. Every rejection from this module is one of these. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
    readonly retryable: boolean,
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** True when the caller aborted, which must never surface as an error state. */
  get isAborted(): boolean {
    return this.code === "aborted";
  }
}

/**
 * Generic over the SCHEMA, not over a hand-written result type.
 *
 * This matters: `z.ZodType<T>` would force the schema's input and output types
 * to match, which breaks every schema using `.default()` (where the field is
 * optional on the wire but guaranteed after parsing). Inferring from the schema
 * gives us the parsed shape and keeps the two in sync automatically.
 */
interface RequestOptions<S extends z.ZodTypeAny> {
  path: string;
  schema: S;
  method?: "GET" | "POST";
  body?: unknown;
  signal?: AbortSignal;
  requestId?: string;
  timeoutMs?: number;
}

const DEFAULT_TIMEOUT_MS = 20_000;

/**
 * Combine a caller's abort signal with our own timeout.
 *
 * `AbortSignal.any` is widely available but we keep a manual fallback so an
 * older browser degrades to "timeout works, caller cancel works" rather than
 * throwing at module load.
 */
function withTimeout(
  signal: AbortSignal | undefined,
  timeoutMs: number,
): { signal: AbortSignal; cleanup: () => void } {
  const controller = new AbortController();
  const timer = setTimeout(
    () => controller.abort(new DOMException("Request timed out", "TimeoutError")),
    timeoutMs,
  );

  if (signal) {
    if (signal.aborted) {
      controller.abort(signal.reason);
    } else {
      signal.addEventListener("abort", () => controller.abort(signal.reason), {
        once: true,
      });
    }
  }

  return {
    signal: controller.signal,
    cleanup: () => clearTimeout(timer),
  };
}

async function request<S extends z.ZodTypeAny>({
  path,
  schema,
  method = "GET",
  body,
  signal,
  requestId,
  timeoutMs = DEFAULT_TIMEOUT_MS,
}: RequestOptions<S>): Promise<z.infer<S>> {
  const id = requestId ?? newRequestId();
  const { signal: combined, cleanup } = withTimeout(signal, timeoutMs);

  let response: Response;
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      signal: combined,
      headers: {
        Accept: "application/json",
        [REQUEST_ID_HEADER]: id,
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (cause) {
    cleanup();
    if (cause instanceof DOMException && cause.name === "AbortError") {
      // The caller superseded this request. Not an error condition.
      throw new ApiError("aborted", "Request cancelled.", 0, false, id);
    }
    if (cause instanceof DOMException && cause.name === "TimeoutError") {
      throw new ApiError("timeout", "The request timed out.", 0, true, id);
    }
    throw new ApiError(
      "network_error",
      "Could not reach the atlas service. Check your connection and try again.",
      0,
      true,
      id,
    );
  }
  cleanup();

  const serverRequestId = response.headers.get(REQUEST_ID_HEADER) ?? id;

  if (!response.ok) {
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const parsed = errorResponseSchema.safeParse(payload);
    if (parsed.success) {
      throw new ApiError(
        parsed.data.error.code,
        parsed.data.error.message,
        response.status,
        parsed.data.error.retryable,
        parsed.data.request_id,
      );
    }
    throw new ApiError(
      "http_error",
      `Request failed (${response.status}).`,
      response.status,
      response.status >= 500,
      serverRequestId,
    );
  }

  let json: unknown;
  try {
    json = await response.json();
  } catch {
    throw new ApiError("invalid_response", "The response was not valid JSON.", 200, true, serverRequestId);
  }

  const result = schema.safeParse(json);
  if (!result.success) {
    // A schema failure is a contract violation, not a user error: surface it
    // loudly in development and fail safe in production.
    if (env.isDevelopment) {
      console.error("API response failed validation", path, result.error.format());
    }
    throw new ApiError(
      "invalid_response",
      "The atlas service returned an unexpected response.",
      200,
      false,
      serverRequestId,
    );
  }

  return result.data;
}

type CallOptions<S extends z.ZodTypeAny> = Omit<
  RequestOptions<S>,
  "path" | "schema" | "method" | "body"
>;

export const apiClient = {
  get<S extends z.ZodTypeAny>(
    path: string,
    schema: S,
    options: CallOptions<S> = {},
  ): Promise<z.infer<S>> {
    return request({ ...options, path, schema, method: "GET" });
  },
  post<S extends z.ZodTypeAny>(
    path: string,
    schema: S,
    body: unknown,
    options: CallOptions<S> = {},
  ): Promise<z.infer<S>> {
    return request({ ...options, path, schema, method: "POST", body });
  },
};

/** Build a query string, omitting empty values. */
export function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const rendered = search.toString();
  return rendered ? `?${rendered}` : "";
}
