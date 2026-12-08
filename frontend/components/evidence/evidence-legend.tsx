import { EvidenceBadge } from "@/components/evidence/evidence-badge";
import { EVIDENCE_META } from "@/lib/evidence";
import type { EvidenceStatus } from "@/lib/api/types";

const ORDER: EvidenceStatus[] = ["measured", "estimated", "hypothesis", "unknown"];

export function EvidenceLegend({ compact = false }: { compact?: boolean }) {
  return (
    <div className={compact ? "grid gap-4 sm:grid-cols-2 lg:grid-cols-4" : "grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-4"}>
      {ORDER.map((status) => (
        <div key={status} className="bg-card p-4">
          <EvidenceBadge status={status} size="md" />
          <p className="mt-3 text-sm leading-relaxed text-muted">{EVIDENCE_META[status].definition}</p>
        </div>
      ))}
    </div>
  );
}
