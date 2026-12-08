"use client";

import { RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-20 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">This page could not be rendered.</h1>
      <p className="mt-3 text-md leading-relaxed text-muted">
        No result was changed. Try again; if it keeps failing, the API may be unreachable.
      </p>
      <Button variant="secondary" size="md" className="mt-6" onClick={reset}>
        <RefreshCw size={14} aria-hidden /> Try again
      </Button>
    </div>
  );
}
