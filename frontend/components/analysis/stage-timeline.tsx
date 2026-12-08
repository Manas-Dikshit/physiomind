"use client";

import { AlertTriangle, Check, Circle, Loader2, WifiOff } from "lucide-react";

import { cn } from "@/lib/cn";
import { STAGE_LABEL } from "@/lib/sse/stages";
import type { StageState } from "@/lib/sse/stages";
import { Chip } from "@/components/ui/chip";

function duration(ms: number | null): string | null {
  if (ms === null) return null;
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function clock(iso: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function StageTimeline({
  stages,
  connected,
  transportError,
  mocked,
}: {
  stages: StageState[];
  connected: boolean;
  transportError: boolean;
  mocked: boolean;
}) {
  const running = stages.find((s) => s.status === "running");
  const failed = stages.find((s) => s.status === "error");
  const done = stages.filter((s) => s.status === "done").length;
  const announcement = failed
    ? `Stage ${STAGE_LABEL[failed.stage]} failed.`
    : running
      ? `Stage ${STAGE_LABEL[running.stage]} is running.`
      : `Pipeline finished. ${done} of ${stages.length} stages complete.`;

  return (
    <section aria-labelledby="pipeline-heading" className="rounded-lg border border-line bg-card">
      <div className="flex flex-wrap items-center gap-2 border-b border-line/70 px-4 py-3">
        <h2 id="pipeline-heading" className="text-sm font-semibold">Pipeline</h2>
        {mocked ? <Chip tone="info">Demo stages</Chip> : null}
        <span className="ml-auto flex items-center gap-2 text-2xs text-faint">
          {transportError ? (
            <>
              <WifiOff size={12} className="text-warn" aria-hidden />
              <span className="text-warn">Live stream interrupted — reconnecting</span>
            </>
          ) : connected && running ? (
            <>
              <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-ok" />
              live
            </>
          ) : failed ? (
            <span className="text-danger">failed</span>
          ) : done === stages.length ? (
            <span className="text-ok">complete</span>
          ) : (
            <span>waiting for the server</span>
          )}
        </span>
      </div>

      <ol className="grid grid-cols-2 gap-px bg-line sm:grid-cols-4 lg:grid-cols-7">
        {stages.map((s, i) => {
          const Icon =
            s.status === "done" ? Check : s.status === "running" ? Loader2 : s.status === "error" ? AlertTriangle : Circle;
          const d = duration(s.durationMs);
          const t = clock(s.startedAt);
          return (
            <li
              key={s.stage}
              aria-current={s.status === "running" ? "step" : undefined}
              className={cn("bg-card px-3 py-2.5", s.status === "pending" && "opacity-70")}
            >
              <span
                className={cn(
                  "flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-wider",
                  s.status === "done" && "text-ok",
                  s.status === "running" && "text-primary",
                  s.status === "error" && "text-danger",
                  s.status === "pending" && "text-faint",
                )}
              >
                <Icon
                  size={12}
                  aria-hidden
                  className={cn(s.status === "running" && "motion-safe:animate-spin")}
                />
                {STAGE_LABEL[s.stage]}
              </span>
              <span className="num mt-1 block text-2xs text-faint">
                {s.status === "pending"
                  ? `step ${i + 1}`
                  : [t, d].filter(Boolean).join(" · ") || s.status}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="sr-only" role="status" aria-live="polite">
        {announcement}
      </p>
    </section>
  );
}
