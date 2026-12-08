"use client";

import { type ReactNode, useEffect, useState } from "react";

import { MOCK_MODE } from "@/lib/env";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { ThemeProvider, useTheme } from "next-themes";
import { Toaster } from "sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

function makeClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30_000, gcTime: 5 * 60_000 },
      mutations: { retry: 0 },
    },
  });
}

function MockGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(!MOCK_MODE);
  useEffect(() => {
    if (!MOCK_MODE) return;
    let cancelled = false;
    import("@/mocks/browser").then(async ({ worker }) => {
      await worker.start({ onUnhandledRequest: "bypass", quiet: true });
      if (!cancelled) setReady(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  if (!ready) {
    return (
      <div className="grid min-h-dvh place-items-center bg-base text-xs text-muted" role="status">
        Preparing the analysis workspace…
      </div>
    );
  }
  return <>{children}</>;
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
            <MockGate>{children}</MockGate>
            <ThemedToaster />
          </TooltipProvider>
        </QueryClientProvider>
      </MotionConfig>
    </ThemeProvider>
  );
}
