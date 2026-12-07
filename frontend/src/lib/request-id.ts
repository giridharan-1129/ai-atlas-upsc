/**
 * Client-generated request identifiers.
 *
 * Every submission carries a unique id, which gives us idempotency against
 * double-submits and lets one student query be correlated across the browser,
 * the API and the database logs (spec 4.1, 12.1).
 */

export function newRequestId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  // Fallback for older browsers / non-secure contexts.
  return `req-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 11)}`;
}
