import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import manifest from "@/fixtures/manifest.json";
import { FileProbeSchema, ResultSchema } from "@/lib/schema/result";

/**
 * The fixtures are the contract we build against until the FastAPI layer
 * exists. If a backend rule changes, regenerate them and fix the schema here.
 */
const FIXTURES = join(process.cwd(), "fixtures");

function read(path: string): unknown {
  return JSON.parse(readFileSync(join(FIXTURES, path), "utf8")) as unknown;
}

describe("generated fixtures", () => {
  it("covers every file state and all three domains", () => {
    const states = new Set(manifest.map((m) => m.state));
    const domains = new Set(manifest.map((m) => m.domain));
    expect([...states].sort()).toEqual([
      "corrupted",
      "incomplete",
      "insufficient",
      "unsupported",
      "valid",
    ]);
    expect([...domains].sort()).toEqual(["cardio", "neuro", "pulmo"]);
  });

  for (const entry of manifest) {
    it(`${entry.id} probe matches its manifest entry`, () => {
      const probe = FileProbeSchema.parse(read(`probes/${entry.id}.json`));
      expect(probe.state).toBe(entry.state);
      expect(probe.upload_id).toBe(entry.uploadId);
      expect(probe.extension_mismatch).toBe(entry.extensionMismatch);
    });

    if (entry.analysisId) {
      it(`${entry.id} result satisfies every evidence invariant`, () => {
        const result = ResultSchema.parse(read(`results/${entry.id}.json`));
        expect(result.analysis_id).toBe(entry.analysisId);
        expect(result.domain).toBe(entry.domain);
        expect(result.file.upload_id).toBe(entry.uploadId);
        expect(result.parameters).toHaveLength(entry.parameterCount);
        expect(result.parameters.filter((p) => p.status === "unknown")).toHaveLength(
          entry.unknownCount,
        );
        expect(result.findings).toHaveLength(entry.findingCount);
      });
    }
  }

  it("rejects an Unknown parameter that carries a value", () => {
    const result = read("results/cardio-valid.json") as {
      parameters: { status: string; value: number | null }[];
    };
    const unknown = result.parameters.find((p) => p.status === "unknown");
    expect(unknown).toBeDefined();
    unknown!.value = 1;
    expect(ResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects a probe marked valid without a signal summary", () => {
    const probe = read("probes/cardio-valid.json") as Record<string, unknown>;
    probe.summary = null;
    expect(FileProbeSchema.safeParse(probe).success).toBe(false);
  });
});
