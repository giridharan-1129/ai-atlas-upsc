/**
 * Public runtime configuration.
 *
 * Only NEXT_PUBLIC_* values appear here, and only values that are safe in a
 * browser bundle. API keys, database URLs and model credentials are server-side
 * only and reach the browser - if at all - through GET /api/v1/map/config.
 */

const DEFAULT_API_BASE = "http://localhost:8000/api/v1";

function readApiBase(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const value = raw && raw.length > 0 ? raw : DEFAULT_API_BASE;
  // Normalise away a trailing slash so path joining is unambiguous.
  return value.endsWith("/") ? value.slice(0, -1) : value;
}

export const env = {
  apiBaseUrl: readApiBase(),
  isDevelopment: process.env.NODE_ENV === "development",
} as const;
