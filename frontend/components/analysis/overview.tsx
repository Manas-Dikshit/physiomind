"use client";

import { ArrowRight, ShieldCheck } from "lucide-react";
import type { CSSProperties } from "react";

import type { EvidenceStatus, Result } from "@/lib/api/types";
import { DOMAIN_META } from "@/lib/domains";
import { EVIDENCE_META } from "@/lib/evidence";
import { formatDuration, formatNumber, formatWithInterval } from "@/lib/format/number";
import { EvidenceBadge } from "@/components/evidence/evidence-badge";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";
import { Chip } from "@/components/ui/chip";
import type { AnalysisTab } from "@/lib/tabs";

const STRENGTH: Record<EvidenceStatus, number> = {
  measured: 0,
  estimated: 1,
  hypothesis: 2,
  unknown: 3,
};

export function Overview({
  result,
  onTab,
}: {
  result: Result;
  onTab: (tab: AnalysisTab) => void;
}) {
  const meta = DOMAIN_META[result.domain];
  const unknown = result.parameters.filter((p) => p.status === "unknown");
  const key = result.parameters
    .filter((p) => p.status !== "unknown")
    .sort((a, b) => STRENGTH[a.status] - STRENGTH[b.status])
    .slice(0, 6);
  const top = result.findings.slice(0, 3);
  const s = result.signal;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line lg:grid-cols-4">
        {[
          { label: "Channels", value: String(s.n_channels) },
          { label: "Sampling rate", value: s.fs_hz === null ? "mixed / unknown" : `${formatNumber(s.fs_hz)} Hz` },
          { label: "Duration", value: formatDuration(s.duration_s) },
          { label: "Engine", value: `v${result.engine_version}` },
        ].map((stat) => (
          <div key={stat.label} className="bg-card px-4 py-3">
            <p className="text-2xs uppercase tracking-wider text-faint">{stat.label}</p>
            <p className="num mt-1 text-md text-ink">{stat.value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.15fr_1fr]">
        <Panel className="p-4 sm:p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold">Key parameters</h2>
            <button
              type="button"
              onClick={() => onTab("parameters")}
              className="inline-flex items-center gap-1 text-2xs text-primary hover:underline"
            >
              All parameters <ArrowRight size={12} aria-hidden />
            </button>
          </div>
          {key.length ? (
            <ul className="mt-3 divide-y divide-line/60">
              {key.map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm text-ink">{p.name}</p>
                    <EvidenceBadge status={p.status} />
                  </div>
                  <span className="num shrink-0 text-sm text-ink">
                    {formatWithInterval(p.value, p.interval, p.unit)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-muted">No parameter was supported by this recording.</p>
          )}
        </Panel>

        <Panel className="p-4 sm:p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold">Top findings</h2>
            <button
              type="button"
              onClick={() => onTab("findings")}
              className="inline-flex items-center gap-1 text-2xs text-primary hover:underline"
            >
              Queue <ArrowRight size={12} aria-hidden />
            </button>
          </div>
          {top.length ? (
            <ol className="mt-3 space-y-3">
              {top.map((f) => (
                <li key={f.id} className="flex items-start gap-2.5">
                  <span className="mono mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border border-line text-2xs text-muted">
                    {f.rank}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm text-ink">{f.title}</p>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <EvidenceBadge status={f.status} />
                      <span className="text-2xs text-faint">coverage {Math.round(f.score_coverage * 100)}%</span>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-3 text-sm text-muted">
              No finding passed the priority thresholds. This is a valid outcome; every parameter is
              still reported.
            </p>
          )}
        </Panel>
      </div>

      {unknown.length ? (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-raised/50 px-4 py-3">
          <span className="flex items-center gap-2 text-sm text-ink">
            <span
              className="mark mark-unknown"
              style={{ "--mark": EVIDENCE_META.unknown.varName } as CSSProperties}
              aria-hidden
            />
            {unknown.length} parameter{unknown.length === 1 ? "" : "s"} is Unknown
          </span>
          <span className="text-xs text-muted">
            Each has a stated reason and the conditions that would resolve it.
          </span>
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => onTab("parameters")}>
            Read the unknowns
          </Button>
        </div>
      ) : null}

      <Panel className="p-4 sm:p-5">
        <h2 className="text-sm font-semibold">Limitations of this result</h2>
        {result.limitations.length ? (
          <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-muted">
            {result.limitations.map((l) => <li key={l}>{l}</li>)}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-muted">No additional limitations were reported.</p>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line/60 pt-3 text-2xs text-muted">
          <Chip tone="ok">
            <ShieldCheck size={12} aria-hidden /> Schema and invariants verified
          </Chip>
          <span>
            {meta.name} · {formatLabelSafe(result.file.detected_format)} · seed {result.seed}
          </span>
        </div>
      </Panel>
    </div>
  );
}

function formatLabelSafe(format: string | null): string {
  if (!format) return "unrecognised format";
  return format;
}
