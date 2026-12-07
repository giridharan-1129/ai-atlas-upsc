"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

/**
 * Single server-state cache owner.
 *
 * Spec 5.1 is explicit that if TanStack Query is used there must be exactly
 * one cache owner, so entity details, map config and viewport features all go
 * through this client rather than through bespoke hooks that cache separately.
 */
export function AppProviders({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // Geography is static data: refetching on focus is pure waste.
            refetchOnWindowFocus: false,
            retry: 1,
            staleTime: 5 * 60 * 1000,
            gcTime: 30 * 60 * 1000,
          },
        },
      }),
  );

  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
