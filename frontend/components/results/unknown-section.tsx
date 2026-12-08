import type { Parameter } from "@/lib/api/types";
import { IDENTIFIABILITY_META } from "@/lib/evidence";
import { EvidenceBadge, IdentifiabilityChip } from "@/components/evidence/evidence-badge";
import { Panel } from "@/components/ui/panel";
import { GlossaryTerm } from "@/components/ui/glossary-term";

export function UnknownSection({ parameters }: { parameters: Parameter[] }) {
  if (parameters.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-line bg-raised/30 p-5">
        <p className="text-sm font-medium text-ink">No parameter is Unknown.</p>
        <p className="mt-1 text-sm text-muted">
          Every requested parameter was supported by this recording. Unidentifiable quantities are
          still listed under Uncertainty.
        </p>
      </div>
    );
  }

  return (
    <section aria-labelledby="unknown-heading" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="unknown-heading" className="text-md font-semibold">
          Unknown, with reasons
        </h3>
        <span className="text-2xs text-faint">
          {parameters.length} parameter{parameters.length === 1 ? "" : "s"} not answerable from this recording
        </span>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {parameters.map((p) => {
          const reason =
            p.limitations[0] ??
            `The recording does not contain enough evidence to determine ${p.name}.`;
          return (
            <Panel key={p.id} as="article" className="flex flex-col p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold text-ink">{p.name}</h4>
                  <p className="mono mt-0.5 truncate text-2xs text-faint">{p.id}</p>
                </div>
                <EvidenceBadge status="unknown" />
              </div>

              <p className="mt-3 text-sm leading-relaxed text-muted">{reason}</p>

              <div className="mt-3">
                <p className="text-2xs font-semibold uppercase tracking-wider text-faint">
                  Becomes knowable when
                </p>
                <ul className="mt-1.5 space-y-1.5">
                  {p.unknown_when.map((condition) => (
                    <li key={condition} className="flex items-start gap-2 text-xs text-muted">
                      <span aria-hidden className="mt-1 size-1.5 shrink-0 rounded-full border border-faint" />
                      {condition}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line/60 pt-3">
                <IdentifiabilityChip value={p.identifiability} />
                <span className="text-2xs text-faint">
                  {IDENTIFIABILITY_META[p.identifiability].hint}
                </span>
              </div>
            </Panel>
          );
        })}
      </div>
      <p className="text-2xs text-faint">
        An <GlossaryTerm term="unknown" /> is a result, not a missing value. Conditions are reported
        exactly as the engine states them.
      </p>
    </section>
  );
}
