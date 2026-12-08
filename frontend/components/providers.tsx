"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import dynamic from "next/dynamic";
import { ThemeProvider, useTheme } from "next-themes";
import { type ReactNode, useState } from "react";
import { Toaster } from "sonner";

import { TooltipProvider } from "@/components/ui/tooltip";
import { MOCK_MODE } from "@/lib/env";

/**
 * In fixture mode only, wait for the mock service worker before rendering so
 * no request races it. Production renders without this gate and keeps SSR.
 */
const MockGate = MOCK_MODE
  ? dynamic(() => import("./mock-gate").then((m) => m.MockGate), {
      ssr: false,
      loading: () => (
        <div className="grid min-h-dvh place-items-center bg-base text-xs text-muted" role="status">
          Preparing the analysis workspace…
        </div>
      ),
    })
  : null;

function makeClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30_000, gcTime: 5 * 60_000 },
      mutations: { retry: 0 },
    },
  });
}

function ThemedToaster() {
  const { resolvedTheme } = useTheme();
  return (
    <Toaster
      theme={resolvedTheme === "light" ? "light" : "dark"}
      position="bottom-right"
      richColors
      closeButton
    />
  );
}

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(makeClient);
  return (
    <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false} disableTransitionOnChange>
      <MotionConfig reducedMotion="user">
        <QueryClientProvider client={client}>
          <TooltipProvider delayDuration={200} skipDelayDuration={100}>
            {MockGate ? <MockGate>{children}</MockGate> : children}
            <ThemedToaster />
          </TooltipProvider>
        </QueryClientProvider>
      </MotionConfig>
    </ThemeProvider>
  );
}
