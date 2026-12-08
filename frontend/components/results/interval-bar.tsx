"use client";

import type { EvidenceStatus, Interval } from "@/lib/api/types";
import { EVIDENCE_META } from "@/lib/evidence";
import { formatInterval } from "@/lib/format/number";

/** Whisker drawn to scale across the interval, with the value marked. */
export function IntervalBar({
  value,
  interval,
  unit,
  status,
}: {
  value: number;
  interval: Interval;
  unit: string | null;
  status: EvidenceStatus;
}) {
  const width = 92;
  const pad = 5;
  const span = interval.high - interval.low || 1;
  const at = (v: number) => pad + ((v - interval.low) / span) * (width - pad * 2);
  const cx = Math.min(width - pad, Math.max(pad, at(value)));
  const level = Math.round(interval.level * 100);
  const text = formatInterval(interval, unit);
  return (
    <span className="inline-flex items-center gap-2">
      <svg width={width} height={16} viewBox={`0 0 ${width} 16`} aria-hidden className="shrink-0 text-faint">
        <line x1={pad} x2={width - pad} y1={8} y2={8} stroke="currentColor" strokeWidth={1} />
        <line x1={pad} x2={pad} y1={4} y2={12} stroke="currentColor" strokeWidth={1} />
        <line x1={width - pad} x2={width - pad} y1={4} y2={12} stroke="currentColor" strokeWidth={1} />
        <circle cx={cx} cy={8} r={2.6} fill={EVIDENCE_META[status].varName} />
      </svg>
      <span className="num whitespace-nowrap text-2xs text-muted" title={`${level}% ${interval.method} interval`}>
        {text}
      </span>
    </span>
  );
}
