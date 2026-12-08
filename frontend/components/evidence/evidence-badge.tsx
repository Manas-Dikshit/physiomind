import type { CSSProperties } from "react";

import type { EvidenceStatus, Identifiability } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { EVIDENCE_META, IDENTIFIABILITY_META } from "@/lib/evidence";
import { Tooltip } from "@/components/ui/tooltip";

const TONE: Record<Identifiability, string> = {
  identifiable: "border-line text-ink",
  weakly_constrained: "border-warn/40 text-warn",
  coupled: "border-primary/40 text-primary",
  unidentifiable: "border-muted/40 text-muted",
};

export function EvidenceMark({
  status,
  className,
}: {
  status: EvidenceStatus;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cn("mark", `mark-${status}`, className)}
      style={{ "--mark": EVIDENCE_META[status].varName } as CSSProperties}
    />
  );
}

export function EvidenceBadge({
  status,
  size = "sm",
  className,
}: {
  status: EvidenceStatus;
  size?: "sm" | "md";
  className?: string;
}) {
  const meta = EVIDENCE_META[status];
  return (
    <Tooltip
      content={
        <>
          <span className="font-semibold">{meta.label}.</span> {meta.definition}
        </>
      }
    >
      <span
        tabIndex={0}
        style={{ color: meta.varName }}
        className={cn(
          "inline-flex select-none items-center gap-1.5 whitespace-nowrap rounded-full border font-medium",
          "border-current/30 bg-current/5",
          size === "sm" ? "px-2 py-0.5 text-2xs" : "px-2.5 py-1 text-xs",
          className,
        )}
      >
        <EvidenceMark status={status} />
        {meta.label}
      </span>
    </Tooltip>
  );
}

export function IdentifiabilityChip({ value }: { value: Identifiability }) {
  const meta = IDENTIFIABILITY_META[value];
  return (
    <Tooltip content={meta.hint}>
      <span
        tabIndex={0}
        className={cn(
          "inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-2xs",
          TONE[value],
        )}
      >
        {meta.short}
      </span>
    </Tooltip>
  );
}
