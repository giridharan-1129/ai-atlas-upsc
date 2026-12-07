"use client";

import { useEffect, useState } from "react";

/**
 * Subscribe to a media query.
 *
 * Starts `false` on the server and during the first client render so markup
 * matches and there is no hydration mismatch; the real value lands in the
 * effect immediately after.
 */
export function useMediaQuery(queryText: string): boolean {
  const [matches, setMatches] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const list = window.matchMedia(queryText);
    setMatches(list.matches);

    const onChange = (event: MediaQueryListEvent) => setMatches(event.matches);
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  }, [queryText]);

  return matches;
}

/** Desktop breakpoint for the workspace layout. */
export const useIsDesktop = () => useMediaQuery("(min-width: 1024px)");
export const useIsMobile = () => useMediaQuery("(max-width: 767px)");
export const useReducedMotion = () =>
  useMediaQuery("(prefers-reduced-motion: reduce)");
