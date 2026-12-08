import type { EvidenceStatus, Identifiability } from "./api/types";

export const EVIDENCE_META: Record<
  EvidenceStatus,
  { label: string; definition: string; varName: string }
> = {
  measured: {
    label: "Measured",
    definition: "Present directly in the recording, with provenance.",
    varName: "var(--measured)",
  },
  estimated: {
    label: "Estimated",
    definition:
      "Recovered under stated assumptions. An interval is shown whenever one can be justified.",
    varName: "var(--estimated)",
  },
  hypothesis: {
    label: "Hypothesis",
    definition:
      "A plausible interpretation that needs further evidence. It carries no point interval.",
    varName: "var(--hypothesis)",
  },
  unknown: {
    label: "Unknown",
    definition:
      "The recording cannot support a value. The reason, and what would make it possible, are shown.",
    varName: "var(--unknown)",
  },
};

export const IDENTIFIABILITY_META: Record<
  Identifiability,
  { label: string; short: string; hint: string }
> = {
  identifiable: {
    label: "Recoverable",
    short: "Identifiable",
    hint: "The signal determines this value under stated assumptions.",
  },
  weakly_constrained: {
    label: "Weakly constrained",
    short: "Weak",
    hint: "The signal constrains this value, but the interval is wide.",
  },
  coupled: {
    label: "Coupled",
    short: "Coupled",
    hint: "Only a combination of quantities is determined; the parts are not separable.",
  },
  unidentifiable: {
    label: "Unidentifiable",
    short: "Unidentifiable",
    hint: "No amount of processing recovers this from the supplied signal.",
  },
};

export const CRITERION_ORDER = [
  "novelty",
  "repeatability",
  "plausibility",
  "reliability",
  "significance",
  "feasibility",
] as const;

export const CRITERION_LABEL: Record<string, string> = {
  novelty: "Novelty",
  repeatability: "Repeatability",
  plausibility: "Plausibility",
  reliability: "Reliability",
  significance: "Significance",
  feasibility: "Feasibility",
};
