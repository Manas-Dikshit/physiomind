import { describe, expect, it } from "vitest";

import manifest from "@/fixtures/manifest.json";
import {
  caseForUpload,
  probeByUploadId,
  resultByAnalysisId,
  FIXTURES,
} from "@/mocks/fixtures";

describe("mock API fixture selection", () => {
  it("resolves every upload id the manifest exposes", () => {
    for (const entry of manifest) {
      expect(probeByUploadId(entry.uploadId), entry.id).not.toBeNull();
    }
  });

  it("resolves every analysis id the manifest exposes", () => {
    for (const entry of manifest) {
      if (!entry.analysisId) continue;
      const result = resultByAnalysisId(entry.analysisId);
      expect(result, entry.id).not.toBeNull();
      expect(result!.domain).toBe(entry.domain);
    }
  });

  it("routes a file name to its own case within its domain", () => {
    for (const entry of manifest) {
      expect(caseForUpload(entry.mockFile, entry.domain)?.id, entry.id).toBe(entry.id);
    }
  });

  it("falls back to a valid analysed case for an unknown file in each domain", () => {
    for (const domain of ["cardio", "pulmo", "neuro"] as const) {
      const entry = caseForUpload("unfamiliar-upload.bin", domain);
      expect(entry, domain).toBeDefined();
      expect(entry!.state).toBe("valid");
      expect(entry!.analysisId).not.toBeNull();
    }
  });

  it("keeps manifest ids unique", () => {
    const ids = FIXTURES.map((f) => f.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
