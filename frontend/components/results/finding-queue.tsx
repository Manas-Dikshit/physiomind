"use client";

import { Info } from "lucide-react";

import type { CriterionScore, Finding, Parameter, Provenance } from "@/lib/api/types";
import { CRITERION_LABEL, CRITERION_ORDER } from "@/lib/evidence";
import { EvidenceBadge } from "@/components/evidence/evidence-badge";
import { Chip } from "@/components/ui/chip";
import { Panel } from "@/components/ui/panel";
import { formatPercent } from "@/lib/format/number";

function CriterionBar({ score }: { score: CriterionScore }) {
  const known = score.score !== null;
  const pct = known ? Math.round((score.score as number) * 100) : 0;
  return (
    <div title={score.basis || undefined}>
      <div className="flex items-baseline justify-between gap-1">
        <span className="text-2xs text-faint">{CRITERION_LABEL[score.criterion]}</span>
        <span className="num text-2xs text-muted">{known ? pct : "n/s"}</span>
      </div>
      <div
        className={
          known
            ? "mt-1 h-1.5 overflow-hidden rounded-full bg-line"
            : "hatch mt-1 h-1.5 overflow-hidden rounded-full border border-line/80 bg-transparent text-faint"
        }
      >
        {known ? (
          <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
        ) : (
          <span className="sr-only">Not scored: {score.basis || "no evidence"}</span>
        )}
      </div>
    </div>
  );
}

export function FindingQueue({
  findings,
  parameters,
  onEvidence,
}: {
  findings: Finding[];
  parameters: Parameter[];
  onEvidence: (p: Provenance) => void;
}) {
  const byId = new Map(parameters.map((p) => [p.id, p]));

  if (findings.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-line bg-raised/30 p-6">
        <p className="text-md font-medium text-ink">No finding passed the priority thresholds.</p>
        <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted">
          This is a normal outcome, including for clean recordings. The parameter table still holds
          every supported value, and Unknown results are listed with their reasons.
        </p>
      </div>
    );
  }

  return (
    <ol className="space-y-4">
      {findings.map((f) => (
        <li key={f.id}>
          <Panel as="article" className="p-4 sm:p-5">
            <div className="flex flex-wrap items-start gap-3">
              <span className="mono grid size-8 shrink-0 place-items-center rounded-full border border-line bg-raised text-xs text-muted">
                {f.rank}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-md font-semibold text-ink">{f.title}</h3>
                  <EvidenceBadge status={f.status} />
                  {f.flags.map((flag) => (
                    <Chip key={flag} tone="warn">
                      {flag.replaceAll("_", " ")}
                    </Chip>
                  ))}
                </div>
                <p className="mono mt-0.5 text-2xs text-faint">{f.id}</p>
              </div>
              <div className="text-right">
                <p className="num text-sm text-ink">{f.priority_score.toFixed(3)}</p>
                <p className="text-2xs text-faint">priority</p>
              </div>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-ink/90">{f.description}</p>

            <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">
              {CRITERION_ORDER.map((criterion) => {
                const score = f.criteria.find((c) => c.criterion === criterion);
                return score ? (
                  <CriterionBar key={criterion} score={score} />
                ) : (
                  <CriterionBar
                    key={criterion}
                    score={{ criterion, score: null, basis: "Not reported by the engine" }}
                  />
                );
              })}
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line/60 pt-3">
              <div className="flex items-center gap-2">
                <span className="text-2xs uppercase tracking-wider text-faint">Evidence coverage</span>
                <div className="h-1.5 w-24 overflow-hidden rounded-full bg-line" aria-hidden>
                  <div className="h-full rounded-full bg-primary" style={{ width: `${f.score_coverage * 100}%` }} />
                </div>
                <span className="num text-2xs text-muted">{formatPercent(f.score_coverage)}</span>
              </div>
              {f.parameter_ids.length ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-2xs uppercase tracking-wider text-faint">Parameters</span>
                  {f.parameter_ids.map((id) => {
                    const p = byId.get(id);
                    return (
                      <button
                        key={id}
                        type="button"
                        onClick={() =>
                          document.getElementById(`param-${id}`)?.scrollIntoView({ block: "center", behavior: "smooth" })
                        }
                        className="mono rounded-sm border border-line px-1.5 py-0.5 text-2xs text-muted hover:text-ink"
                        title={p?.name ?? id}
                      >
                        {id.split(".").slice(1).join(".")}
                      </button>
                    );
                  })}
                </div>
              ) : null}
              <div className="ml-auto flex flex-wrap gap-1.5">
                {f.evidence.map((e) => (
                  <button
                    key={e.evidence_id}
                    type="button"
                    onClick={() => onEvidence(e)}
                    className="mono rounded-sm border border-line px-1.5 py-0.5 text-2xs text-primary hover:bg-raised"
                  >
                    {e.evidence_id}
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-3 rounded-md border border-line/70 bg-raised/40 p-3">
              <p className="text-2xs font-semibold uppercase tracking-wider text-faint">Why this rank</p>
              <p className="mt-1 text-xs leading-relaxed text-muted">{f.rank_explanation}</p>
            </div>

            {f.alternatives.length ? (
              <div className="mt-3">
                <p className="flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-wider text-faint">
                  <Info size={12} aria-hidden /> Other explanations
                </p>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-muted">
                  {f.alternatives.map((a) => <li key={a}>{a}</li>)}
                </ul>
              </div>
            ) : null}
          </Panel>
        </li>
      ))}
    </ol>
  );
}
