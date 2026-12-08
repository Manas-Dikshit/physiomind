import { setupServer } from "msw/node";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { handlers } from "@/mocks/handlers";

/**
 * Node has no service worker, but the same handlers run here. This proves the
 * mock API answers the client's exact paths instead of only in a browser.
 */
const ORIGIN = "http://localhost";
// MSW resolves relative handler paths against `location`, which Node lacks.
Object.defineProperty(globalThis, "location", { value: new URL(ORIGIN), configurable: true });
const server = setupServer(...handlers);

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterAll(() => server.close());

async function upload(fileName: string, domain: string) {
  const form = new FormData();
  form.append("file", new File(["signal"], fileName));
  form.append("domain", domain);
  return fetch(`${ORIGIN}/api/v1/uploads`, { method: "POST", body: form });
}

describe("mock API contract", () => {
  it("returns a probe for a recognised file name", async () => {
    const res = await upload("resting-ecg.edf", "cardio");
    expect(res.status).toBe(200);
    const probe = await res.json();
    expect(probe.state).toBe("valid");
    expect(probe.upload_id).toBe("up_cardio_valid");
  });

  it("runs an analysis and serves its result", async () => {
    const probe = await (await upload("resting-ecg.edf", "cardio")).json();
    const started = await fetch(`${ORIGIN}/api/v1/analyses`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ upload_id: probe.upload_id, domain: "cardio" }),
    });
    expect(started.status).toBe(202);
    const { analysis_id } = await started.json();
    const result = await fetch(`${ORIGIN}/api/v1/analyses/${analysis_id}/result`);
    expect(result.status).toBe(200);
    expect((await result.json()).analysis_id).toBe(analysis_id);
  });

  it("refuses to analyse an insufficient file", async () => {
    const probe = await (await upload("too-short-ecg.edf", "cardio")).json();
    expect(probe.state).toBe("insufficient");
    const res = await fetch(`${ORIGIN}/api/v1/analyses`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ upload_id: probe.upload_id, domain: "cardio" }),
    });
    expect(res.status).toBe(409);
  });

  it("serves the wrong-domain probe for a mismatched upload", async () => {
    const res = await upload("resting-eeg.edf", "cardio");
    expect((await res.json()).state).toBe("unsupported");
  });
});
