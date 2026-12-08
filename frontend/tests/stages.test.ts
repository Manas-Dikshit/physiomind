import { describe, expect, it } from "vitest";

import {
  initialStages,
  isFinished,
  reduceStageEvent,
  STAGE_ORDER,
  type StageState,
} from "@/lib/sse/stages";

const event = (stage: StageState["stage"], status: "started" | "done" | "error") => ({
  stage,
  status,
  at: "2026-01-01T00:00:00.000Z",
  duration_ms: status === "done" ? 120 : undefined,
});

describe("stage reducer", () => {
  it("starts with every stage pending in pipeline order", () => {
    const stages = initialStages();
    expect(stages.map((s) => s.stage)).toEqual(STAGE_ORDER);
    expect(stages.every((s) => s.status === "pending")).toBe(true);
    expect(isFinished(stages)).toBe(false);
  });

  it("applies started then done without losing the start time", () => {
    let stages = reduceStageEvent(initialStages(), event("identify", "started"));
    stages = reduceStageEvent(stages, event("identify", "done"));
    const identify = stages.find((s) => s.stage === "identify")!;
    expect(identify.status).toBe("done");
    expect(identify.startedAt).toBe("2026-01-01T00:00:00.000Z");
    expect(identify.durationMs).toBe(120);
  });

  it("marks a failure and leaves later stages pending", () => {
    const stages = reduceStageEvent(initialStages(), event("quality", "error"));
    expect(stages.find((s) => s.stage === "quality")!.status).toBe("error");
    expect(stages.find((s) => s.stage === "analyze")!.status).toBe("pending");
  });

  it("is finished only when every stage is done or failed", () => {
    let stages = initialStages();
    for (const stage of STAGE_ORDER) stages = reduceStageEvent(stages, event(stage, "done"));
    expect(isFinished(stages)).toBe(true);
  });

  it("ignores an unknown stage instead of inventing a row", () => {
    const before = initialStages();
    const after = reduceStageEvent(before, {
      ...event("report", "started"),
      stage: "nonsense" as StageState["stage"],
    });
    expect(after).toBe(before);
  });
});
