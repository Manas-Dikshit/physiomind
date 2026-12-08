"use client";

import { type ReactNode, useEffect, useState } from "react";

import { MOCK_MODE } from "@/lib/env";

/**
 * Loaded with ssr:false so the MSW browser build never enters the server
 * graph (its package exports `null` under the node condition).
 */
export function MockGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(!MOCK_MODE);

  useEffect(() => {
    if (!MOCK_MODE) return;
    let cancelled = false;
    import("@/mocks/browser").then(async ({ worker }) => {
      await worker.start({ onUnhandledFrame: "bypass", quiet: true });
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
