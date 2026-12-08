import Link from "next/link";

import type { Domain } from "@/lib/api/types";

const CONTENT: Record<
  Domain,
  { name: string; input: string; output: string; limit: string; accent: string; code: string }
> = {
  cardio: {
    name: "CardioMind",
    input: "ECG · EDF, BDF or delimited text",
    output: "Rate, RR distribution, beat timing, morphology, frontal axis",
    limit: "Surface leads do not reveal where inside the heart a pattern originates.",
    accent: "var(--cardio)",
    code: "ECG",
  },
  pulmo: {
    name: "PulmoMind",
    input: "Flow and volume · spirometry or tidal recording",
    output: "FVC, FEV1, PEF, mid-expiratory flow, tidal rate and variability",
    limit: "Flow alone cannot separate airway behaviour from submaximal effort.",
    accent: "var(--pulmo)",
    code: "RESP",
  },
  neuro: {
    name: "NeuroMind",
    input: "EEG · multi-channel EDF or text",
    output: "Band power, aperiodic slope, bursts, channel relationships",
    limit: "Scalp patterns do not localise their sources; channel coherence includes volume conduction.",
    accent: "var(--neuro)",
    code: "EEG",
  },
};

export function DomainCard({ domain }: { domain: Domain }) {
  const c = CONTENT[domain];
  return (
    <Link
      href={`/${domain}`}
      className="group relative flex flex-col overflow-hidden rounded-lg border border-line bg-card p-5 transition-colors hover:border-muted/50 hairline"
    >
      <span
        aria-hidden
        className="absolute inset-x-0 top-0 h-px opacity-70 transition-opacity group-hover:opacity-100"
        style={{ background: `linear-gradient(90deg, transparent, ${c.accent}, transparent)` }}
      />
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-2 text-md font-semibold">
          <span aria-hidden className="size-2 rounded-full" style={{ background: c.accent }} />
          {c.name}
        </span>
        <span className="mono text-2xs tracking-widest text-faint">{c.code}</span>
      </div>

      <dl className="mt-4 space-y-3 text-sm">
        <div>
          <dt className="text-2xs font-semibold uppercase tracking-[0.12em] text-faint">Signal in</dt>
          <dd className="mt-0.5 text-muted">{c.input}</dd>
        </div>
        <div>
          <dt className="text-2xs font-semibold uppercase tracking-[0.12em] text-faint">Parameters out</dt>
          <dd className="mt-0.5 text-muted">{c.output}</dd>
        </div>
        <div>
          <dt className="text-2xs font-semibold uppercase tracking-[0.12em] text-faint">Honest limit</dt>
          <dd className="mt-0.5 text-ink/90">{c.limit}</dd>
        </div>
      </dl>

      <span className="mt-5 inline-flex items-center gap-1 text-sm text-primary">
        Open {c.name}
        <span aria-hidden className="transition-transform group-hover:translate-x-0.5">→</span>
      </span>
    </Link>
  );
}
