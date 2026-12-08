import { z } from "zod";

/**
 * Zod mirror of the backend Result invariants (core/schema.py). Validate every
 * API result at the boundary; on failure show the integrity screen, never
 * partial data. If the backend adds a rule, add it here in the same PR.
 */

export const EvidenceStatusSchema = z.enum([
  "measured",
  "estimated",
  "hypothesis",
  "unknown",
]);

export const IdentifiabilitySchema = z.enum([
  "identifiable",
  "weakly_constrained",
  "coupled",
  "unidentifiable",
]);

const STRENGTH: Record<z.infer<typeof EvidenceStatusSchema>, number> = {
  measured: 3,
  estimated: 2,
  hypothesis: 1,
  unknown: 0,
};

const DIAGNOSTIC = new RegExp(
  String.raw`\b(diagnos\w*|infarct\w*|epilep\w*|seizure disorder|copd|asthma\w*|fibrillation|tachycardi\w*|bradycardi\w*|prescri\w*|medicat\w*|treatment|therapy|you have|patient has)\b`,
  "i",
);

export const IntervalSchema = z
  .strictObject({
    low: z.number().finite(),
    high: z.number().finite(),
    level: z.number().gt(0).lt(1),
    method: z.enum(["bootstrap", "analytic", "propagated", "range"]),
  })
  .refine((i) => i.low <= i.high, { message: "interval low must be <= high" });

export const ProvenanceSchema = z.strictObject({
  evidence_id: z.string().min(1),
  algorithm: z.string().min(1),
  algorithm_version: z.string().min(1),
  inputs: z.array(z.string()),
  segment: z.tuple([z.number(), z.number()]).nullable(),
  n_observations: z.number().int().nullable(),
  assumptions: z.array(z.string()),
  code_ref: z.string(),
});

export const ParameterSchema = z
  .strictObject({
    id: z.string().min(1),
    name: z.string().min(1),
    value: z.union([z.number().finite(), z.array(z.number().finite())]).nullable(),
    unit: z.string().nullable(),
    status: EvidenceStatusSchema,
    interval: IntervalSchema.nullable(),
    identifiability: IdentifiabilitySchema,
    evidence: z.array(ProvenanceSchema),
    unknown_when: z.array(z.string()).min(1, "unknown_when is required for every parameter"),
    limitations: z.array(z.string()),
    quality_flags: z.array(z.string()),
  })
  .superRefine((p, ctx) => {
    if (p.status === "unknown") {
      if (p.value !== null || p.interval !== null) {
        ctx.addIssue({ code: "custom", message: `${p.id}: an Unknown parameter must have no value or interval` });
      }
      if (p.identifiability === "identifiable") {
        ctx.addIssue({ code: "custom", message: `${p.id}: an Unknown parameter cannot be identifiable` });
      }
      return;
    }
    if (p.value === null) {
      ctx.addIssue({ code: "custom", message: `${p.id}: ${p.status} parameter requires a value` });
    }
    if (p.identifiability === "identifiable" && p.status !== "measured" && p.status !== "estimated") {
      ctx.addIssue({ code: "custom", message: `${p.id}: identifiable requires measured or estimated status` });
    }
    if (p.status === "measured" && p.evidence.length === 0) {
      ctx.addIssue({ code: "custom", message: `${p.id}: a Measured parameter requires provenance` });
    }
    if (p.status === "estimated") {
      if (!p.evidence.some((e) => e.assumptions.length > 0)) {
        ctx.addIssue({ code: "custom", message: `${p.id}: an Estimated parameter requires stated assumptions` });
      }
      if (p.interval === null && !p.quality_flags.includes("no_interval_justified")) {
        ctx.addIssue({ code: "custom", message: `${p.id}: Estimated requires an interval or the no_interval_justified flag` });
      }
    }
    if (p.status === "hypothesis" && p.interval !== null) {
      ctx.addIssue({ code: "custom", message: `${p.id}: a Hypothesis must not carry a point interval` });
    }
  });

export const CriterionScoreSchema = z.strictObject({
  criterion: z.enum([
    "novelty",
    "repeatability",
    "plausibility",
    "reliability",
    "significance",
    "feasibility",
  ]),
  score: z.number().min(0).max(1).nullable(),
  basis: z.string(),
});

export const FindingSchema = z
  .strictObject({
    id: z.string().min(1),
    title: z.string().min(1),
    description: z.string(),
    status: EvidenceStatusSchema,
    parameter_ids: z.array(z.string()),
    evidence: z.array(ProvenanceSchema),
    criteria: z.array(CriterionScoreSchema),
    alternatives: z.array(z.string()),
    flags: z.array(z.string()),
    priority_score: z.number(),
    score_coverage: z.number().min(0).max(1),
    rank: z.number().int().positive(),
    rank_explanation: z.string(),
    is_clinical_claim: z.literal(false),
  })
  .superRefine((f, ctx) => {
    if (f.status === "unknown") {
      ctx.addIssue({ code: "custom", message: `${f.id}: a finding cannot have Unknown status` });
    }
    if ((f.status === "measured" || f.status === "estimated") && f.evidence.length === 0) {
      ctx.addIssue({ code: "custom", message: `${f.id}: ${f.status} finding requires provenance` });
    }
    const names = f.criteria.map((c) => c.criterion);
    if (new Set(names).size !== names.length) {
      ctx.addIssue({ code: "custom", message: `${f.id}: duplicate criterion scores` });
    }
    const text = [f.title, f.description, f.rank_explanation, ...f.alternatives].join(" ");
    if (DIAGNOSTIC.test(text)) {
      ctx.addIssue({ code: "custom", message: `${f.id}: diagnostic vocabulary is not allowed in findings` });
    }
  });

export const IssueSchema = z.strictObject({
  code: z.string(),
  detail: z.string(),
  severity: z.enum(["info", "warning", "error"]),
});

export const CapabilityCheckSchema = z
  .strictObject({
    capability: z.string(),
    supported: z.boolean(),
    reason: z.string().nullable(),
  })
  .refine((c) => c.supported || !!c.reason, { message: "unsupported capability needs a reason" });

export const SignalSummarySchema = z.strictObject({
  n_channels: z.number().int().nonnegative(),
  channel_labels: z.array(z.string()),
  fs_hz: z.number().nullable(),
  fs_hz_by_channel: z.array(z.number().nullable()),
  duration_s: z.number().nullable(),
  n_samples_per_channel: z.array(z.number().int()),
  units: z.array(z.string().nullable()),
  amplitude_min: z.array(z.number().nullable()),
  amplitude_max: z.array(z.number().nullable()),
});

export const FileProbeSchema = z
  .strictObject({
    upload_id: z.string(),
    detected_format: z.string().nullable(),
    declared_extension: z.string().nullable(),
    extension_mismatch: z.boolean(),
    detected_modality: z.enum(["ecg", "resp", "eeg", "unknown"]),
    domain_match: z.enum(["ok", "wrong_domain", "ambiguous"]),
    state: z.enum(["valid", "unsupported", "corrupted", "incomplete", "insufficient"]),
    summary: SignalSummarySchema.nullable(),
    sufficiency: z.array(CapabilityCheckSchema),
    issues: z.array(IssueSchema),
  })
  .refine((p) => p.state !== "valid" || (p.summary !== null && p.sufficiency.some((c) => c.supported)), {
    message: "a valid probe needs a summary and at least one supported capability",
  });

export const InverseSummarySchema = z.strictObject({
  recoverable: z.array(z.string()),
  weakly_constrained: z.array(z.string()),
  coupled: z.array(z.string()),
  unidentifiable: z.array(z.string()),
  alternatives: z.array(z.string()),
});

const DomainSchema = z.enum(["cardio", "pulmo", "neuro"]);

export const ResultSchema = z
  .strictObject({
    analysis_id: z.string().min(1),
    domain: DomainSchema,
    file: FileProbeSchema,
    signal: SignalSummarySchema,
    parameters: z.array(ParameterSchema),
    findings: z.array(FindingSchema),
    inverse: InverseSummarySchema,
    limitations: z.array(z.string()),
    engine_version: z.string(),
    seed: z.number().int(),
    input_sha256: z.string().regex(/^[0-9a-f]{64}$/, "input_sha256 must be a hex sha256"),
  })
  .superRefine((r, ctx) => {
    const ids = r.parameters.map((p) => p.id);
    if (new Set(ids).size !== ids.length) {
      ctx.addIssue({ code: "custom", message: "duplicate parameter ids" });
    }
    const fids = r.findings.map((f) => f.id);
    if (new Set(fids).size !== fids.length) {
      ctx.addIssue({ code: "custom", message: "duplicate finding ids" });
    }
    const byId = new Map(r.parameters.map((p) => [p.id, p]));
    for (const p of r.parameters) {
      if (!p.id.startsWith(`${r.domain}.`)) {
        ctx.addIssue({ code: "custom", message: `${p.id}: parameter id must start with '${r.domain}.'` });
      }
    }
    for (const f of r.findings) {
      for (const pid of f.parameter_ids) {
        const p = byId.get(pid);
        if (!p) {
          ctx.addIssue({ code: "custom", message: `${f.id}: unresolved parameter id ${pid}` });
          continue;
        }
        if (STRENGTH[f.status] > STRENGTH[p.status]) {
          ctx.addIssue({ code: "custom", message: `${f.id}: finding status is stronger than its parameters support` });
        }
      }
    }
    const ranks = r.findings.map((f) => f.rank);
    if (ranks.some((rank, i) => rank !== i + 1)) {
      ctx.addIssue({ code: "custom", message: "findings must be ranked 1..n in order" });
    }
    const buckets: Record<string, string> = {
      recoverable: "identifiable",
      weakly_constrained: "weakly_constrained",
      coupled: "coupled",
      unidentifiable: "unidentifiable",
    };
    for (const [bucket, ident] of Object.entries(buckets)) {
      for (const pid of r.inverse[bucket as keyof typeof r.inverse] as string[]) {
        const p = byId.get(pid);
        if (!p) {
          ctx.addIssue({ code: "custom", message: `inverse.${bucket}: unresolved parameter id ${pid}` });
        } else if (p.identifiability !== ident) {
          ctx.addIssue({ code: "custom", message: `inverse.${bucket}: ${pid} has a different identifiability` });
        }
      }
    }
  });

export type ValidatedResult = z.infer<typeof ResultSchema>;
