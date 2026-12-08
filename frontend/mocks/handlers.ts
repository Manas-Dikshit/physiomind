import { HttpResponse, http } from "msw";

import {
  analysisForUploadId,
  caseForUpload,
  probeByUploadId,
  probeFor,
  resultByAnalysisId,
} from "./fixtures";

const API = "/api/v1";

function problem(status: number, code: string, detail: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, code, detail },
    { status },
  );
}

export const handlers = [
  http.get(`${API}/config`, () =>
    HttpResponse.json({
      max_upload_bytes: 64 * 1024 * 1024,
      retention_ttl_s: 3600,
      supported_formats: ["edf", "edf+", "bdf", "bdf+", "text-delimited", "wfdb-header"],
      engine_version: "0.4.0",
    }),
  ),

  http.post(`${API}/uploads`, async ({ request }) => {
    const form = await request.formData();
    const file = form.get("file");
    const domain = String(form.get("domain") ?? "cardio");
    if (!(file instanceof File)) return problem(400, "missing_file", "No file was supplied.");
    const entry = caseForUpload(file.name, domain);
    if (!entry) {
      return problem(
        415,
        "unrecognised_content",
        "Content matches no supported signal format. No analysis was attempted.",
      );
    }
    return HttpResponse.json(probeFor(entry.id));
  }),

  http.get(`${API}/uploads/:id/probe`, ({ params }) => {
    const probe = probeByUploadId(String(params.id));
    return probe
      ? HttpResponse.json(probe)
      : problem(404, "unknown_upload", "This upload is no longer available.");
  }),

  http.delete(`${API}/uploads/:id`, () => new HttpResponse(null, { status: 204 })),

  http.post(`${API}/analyses`, async ({ request }) => {
    const body = (await request.json()) as { upload_id?: string };
    const analysisId = body.upload_id ? analysisForUploadId(body.upload_id) : null;
    if (!analysisId) {
      return problem(
        409,
        "analysis_not_possible",
        "This file state does not support analysis. Nothing was started.",
      );
    }
    return HttpResponse.json({ analysis_id: analysisId }, { status: 202 });
  }),

  http.get(`${API}/analyses/:id/result`, ({ params }) => {
    const result = resultByAnalysisId(String(params.id));
    return result
      ? HttpResponse.json(result)
      : problem(404, "result_not_ready", "This analysis has no result. It may not have run.");
  }),

  http.delete(`${API}/analyses/:id`, () => new HttpResponse(null, { status: 204 })),
];
