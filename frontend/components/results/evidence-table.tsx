"use client";

import type { Provenance, Result } from "@/lib/api/types";
import { formatNumber } from "@/lib/format/number";
import { EmptyState, Panel } from "@/components/ui/panel";

export function EvidenceTable({
  result,
  onEvidence,
}: {
  result: Result;
  onEvidence: (p: Provenance) => void;
}) {
  const rows: { evidence: Provenance; owner: string }[] = [];
  for (const p of result.parameters) {
    for (const e of p.evidence) rows.push({ evidence: e, owner: p.name });
  }
  for (const f of result.findings) {
    for (const e of f.evidence) rows.push({ evidence: e, owner: f.title });
  }
  const unique = [...new Map(rows.map((r) => [r.evidence.evidence_id, r])).values()];

  if (unique.length === 0) {
    return (
      <EmptyState title="No provenance records">
        This result carries no evidence entries, which should not happen for a validated analysis.
      </EmptyState>
    );
  }

  return (
    <Panel className="overflow-hidden">
      <div className="scroll-x max-h-[68vh] overflow-y-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <caption className="sr-only">Provenance records for parameters and findings</caption>
          <thead className="sticky top-0 z-10 bg-card">
            <tr className="border-b border-line text-2xs uppercase tracking-wider text-faint">
              <th scope="col" className="px-3 py-2.5 font-medium">Evidence</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Algorithm</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Observations</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Linked to</th>
            </tr>
          </thead>
          <tbody>
            {unique.map(({ evidence: e, owner }) => (
              <tr key={e.evidence_id} className="border-b border-line/60 hover:bg-raised/40">
                <td className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => onEvidence(e)}
                    className="mono text-2xs text-primary hover:underline"
                  >
                    {e.evidence_id}
                  </button>
                </td>
                <td className="px-3 py-2.5">
                  <span className="block text-ink">{e.algorithm}</span>
                  <span className="mono block text-2xs text-faint">v{e.algorithm_version}</span>
                </td>
                <td className="num px-3 py-2.5 text-muted">
                  {e.n_observations === null ? "not stated" : formatNumber(e.n_observations)}
                </td>
                <td className="px-3 py-2.5 text-muted">{owner}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="border-t border-line/60 px-3 py-2 text-2xs text-faint">
        Open any evidence id for inputs, segment, assumptions and code reference.
      </p>
    </Panel>
  );
}
