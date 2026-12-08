import type { Identifiability, Parameter, Result } from "@/lib/api/types";
import { IDENTIFIABILITY_META } from "@/lib/evidence";
import { Panel } from "@/components/ui/panel";
import { GlossaryTerm } from "@/components/ui/glossary-term";
import { cn } from "@/lib/cn";

const COLUMNS: { key: keyof Result["inverse"]; ident: Identifiability }[] = [
  { key: "recoverable", ident: "identifiable" },
  { key: "weakly_constrained", ident: "weakly_constrained" },
  { key: "coupled", ident: "coupled" },
  { key: "unidentifiable", ident: "unidentifiable" },
];

export function IdentifiabilityMatrix({
  inverse,
  parameters,
}: {
  inverse: Result["inverse"];
  parameters: Parameter[];
}) {
  const byId = new Map(parameters.map((p) => [p.id, p]));
  return (
    <div className="space-y-4">
      <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
        {COLUMNS.map(({ key, ident }) => {
          const ids = inverse[key] as string[];
          return (
            <div key={key} className="bg-card p-4">
              <div className="flex items-baseline justify-between gap-2">
                <h3 className="text-sm font-semibold">{IDENTIFIABILITY_META[ident].label}</h3>
                <span className="num text-2xs text-faint">{ids.length}</span>
              </div>
              <p className="mt-1 text-2xs leading-relaxed text-muted">
                {IDENTIFIABILITY_META[ident].hint}
              </p>
              {ids.length ? (
                <ul className="mt-3 space-y-1.5">
                  {ids.map((id) => (
                    <li key={id} className="text-xs">
                      <span className="block text-ink">{byId.get(id)?.name ?? id}</span>
                      <span className="mono block text-2xs text-faint">{id}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-xs text-faint">None reported.</p>
              )}
            </div>
          );
        })}
      </div>

      <Panel className="p-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          Alternative explanations
        </h3>
        <p className="mt-1 text-xs text-muted">
          The <GlossaryTerm term="identifiability">inverse problem</GlossaryTerm> has more than one
          consistent answer. These are stated by the engine, not inferred here.
        </p>
        <ul className="mt-3 space-y-2">
          {inverse.alternatives.map((a, i) => (
            <li key={a} className={cn("flex gap-2 text-sm leading-relaxed text-muted")}>
              <span className="mono text-2xs text-faint">{String(i + 1).padStart(2, "0")}</span>
              {a}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
