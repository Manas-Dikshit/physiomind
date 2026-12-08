import type { StageEvent, StageName } from "@/lib/api/types";

export type StageStatus = "pending" | "running" | "done" | "error";

export interface StageState {
  stage: StageName;
  status: StageStatus;
  startedAt: string | null;
  durationMs: number | null;
  detail: string | null;
}

export const STAGE_ORDER: StageName[] = [
  "identify",
  "validate",
  "quality",
  "analyze",
  "rank",
  "interpret",
  "report",
];

export const STAGE_LABEL: Record<StageName, string> = {
  identify: "Identify",
  validate: "Validate",
  quality: "Assess quality",
  analyze: "Analyse signal",
  rank: "Rank findings",
  interpret: "Interpret",
  report: "Build report",
};

export function initialStages(): StageState[] {
  return STAGE_ORDER.map((stage) => ({
    stage,
    status: "pending",
    startedAt: null,
    durationMs: null,
    detail: null,
  }));
}

/** Pure reducer; the server clock is the only time source shown. */
export function reduceStageEvent(state: StageState[], event: StageEvent): StageState[] {
  const index = state.findIndex((s) => s.stage === event.stage);
  if (index === -1) return state;
  const next = state.map((s) => ({ ...s }));
  const target = next[index];
  if (event.status === "started") {
    target.status = "running";
    target.startedAt = event.at;
    target.detail = event.detail ?? null;
  } else if (event.status === "done") {
    target.status = "done";
    target.startedAt = target.startedAt ?? event.at;
    target.durationMs = event.duration_ms ?? null;
    target.detail = event.detail ?? target.detail;
  } else {
    target.status = "error";
    target.startedAt = target.startedAt ?? event.at;
    target.detail = event.detail ?? "This stage failed.";
  }
  return next;
}

export function isFinished(stages: StageState[]): boolean {
  return stages.length > 0 && stages.every((s) => s.status === "done" || s.status === "error");
}
