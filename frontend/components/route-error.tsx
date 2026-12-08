"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";

export function RouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-6">
      <Panel className="border-danger/40 p-6">
        <div className="flex items-start gap-3">
          <AlertTriangle size={20} className="mt-0.5 text-danger" aria-hidden />
          <div>
            <h1 className="text-xl font-semibold">This page could not be rendered</h1>
            <p className="mt-2 max-w-xl text-sm text-muted">
              Nothing was changed and no partial result is shown. Try the page again, or return to a
              known screen.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={reset}>
                <RotateCcw size={13} aria-hidden /> Try again
              </Button>
              <Link
                href="/"
                className="inline-flex h-8 items-center rounded-sm px-3 text-sm text-muted hover:bg-raised hover:text-ink"
              >
                Back to PhysioMind
              </Link>
            </div>
          </div>
        </div>
      </Panel>
    </div>
  );
}
