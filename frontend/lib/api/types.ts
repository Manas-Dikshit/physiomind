/**
 * Types mirror the backend Pydantic contract (backend/physiomind/core/schema.py).
 * TODO(api-codegen): replace with `openapi-typescript` output once the FastAPI
 * layer publishes openapi.json; keep these names stable until then.
 */

export type Domain = "cardio" | "pulmo" | "neuro";
export type Modality = "ecg" | "resp" | "eeg" | "unknown";
export type EvidenceStatus = "measured" | "estimated" | "hypothesis" | "unknown";
export type Identifiability =
  | "identifiable"
  | "weakly_constrained"
  | "coupled"
  | "unidentifiable";
export type FileState =
  | "valid"
  | "unsupported"
  | "corrupted"
  | "incomplete"
  | "insufficient";
export type Criterion =
  | "novelty"
  | "repeatability"
  | "plausibility"
  | "reliability"
  | "significance"
  | "feasibility";
export type IntervalMethod = "bootstrap" | "analytic" | "propagated" | "range";

export interface Interval {
  low: number;
  high: number;
  level: number;
  method: IntervalMethod;
}

export interface Provenance {
  evidence_id: string;
  algorithm: string;
  algorithm_version: string;
  inputs: string[];
  segment: [number, number] | null;
  n_observations: number | null;
  assumptions: string[];
  code_ref: string;
}

export interface Parameter {
  id: string;
  name: string;
  value: number | number[] | null;
  unit: string | null;
  status: EvidenceStatus;
  interval: Interval | null;
  identifiability: Identifiability;
  evidence: Provenance[];
  unknown_when: string[];
  limitations: string[];
  quality_flags: string[];
}

export interface CriterionScore {
  criterion: Criterion;
  score: number | null;
  basis: string;
}

export interface Finding {
  id: string;
  title: string;
  description: string;
  status: EvidenceStatus;
  parameter_ids: string[];
  evidence: Provenance[];
  criteria: CriterionScore[];
  alternatives: string[];
  flags: string[];
  priority_score: number;
  score_coverage: number;
  rank: number;
  rank_explanation: string;
  is_clinical_claim: false;
}

export interface Issue {
  code: string;
  detail: string;
  severity: "info" | "warning" | "error";
}

export interface CapabilityCheck {
  capability: string;
  supported: boolean;
  reason: string | null;
}

export interface SignalSummary {
  n_channels: number;
  channel_labels: string[];
  fs_hz: number | null;
  fs_hz_by_channel: (number | null)[];
  duration_s: number | null;
  n_samples_per_channel: number[];
  units: (string | null)[];
  amplitude_min: (number | null)[];
  amplitude_max: (number | null)[];
}

export interface FileProbe {
  upload_id: string;
  detected_format: string | null;
  declared_extension: string | null;
  extension_mismatch: boolean;
  detected_modality: Modality;
  domain_match: "ok" | "wrong_domain" | "ambiguous";
  state: FileState;
  summary: SignalSummary | null;
  sufficiency: CapabilityCheck[];
  issues: Issue[];
}

export interface InverseSummary {
  recoverable: string[];
  weakly_constrained: string[];
  coupled: string[];
  unidentifiable: string[];
  alternatives: string[];
}

export interface Result {
  analysis_id: string;
  domain: Domain;
  file: FileProbe;
  signal: SignalSummary;
  parameters: Parameter[];
  findings: Finding[];
  inverse: InverseSummary;
  limitations: string[];
  engine_version: string;
  seed: number;
  input_sha256: string;
}

export interface Config {
  max_upload_bytes: number;
  retention_ttl_s: number;
  supported_formats: string[];
  engine_version: string;
}

/** SSE contract expected from the API (typed TODO until the backend defines it). */
export type StageName =
  | "identify"
  | "validate"
  | "quality"
  | "analyze"
  | "rank"
  | "interpret"
  | "report";

export interface StageEvent {
  stage: StageName;
  status: "started" | "done" | "error";
  at: string;
  duration_ms?: number;
  detail?: string;
}

export interface StartAnalysisResponse {
  analysis_id: string;
}
