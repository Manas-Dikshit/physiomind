import type { Config, Domain, FileProbe, Result, StartAnalysisResponse } from "./types";
import { ResultSchema } from "../schema/result";

/** Same-origin proxy defined in next.config.ts; the backend is never public. */
export const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  detail: string;

  constructor(status: number, code: string, detail: string) {
    super(detail || code);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

export class IntegrityError extends Error {
  issues: string[];

  constructor(issues: string[]) {
    super("This result failed the frontend integrity checks.");
    this.issues = issues;
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  let code = `http_${res.status}`;
  let detail = res.statusText;
  try {
    const body = await res.json();
    if (body && typeof body === "object") {
      code = body.code ?? body.type ?? code;
      detail = body.detail ?? body.title ?? detail;
    }
  } catch {
    /* non-JSON error body */
  }
  return new ApiError(res.status, code, detail);
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { signal, headers: { accept: "application/json" } });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

export async function getResult(analysisId: string, signal?: AbortSignal): Promise<Result> {
  const json = await getJson<unknown>(`/analyses/${encodeURIComponent(analysisId)}/result`, signal);
  const parsed = ResultSchema.safeParse(json);
  if (!parsed.success) {
    throw new IntegrityError(parsed.error.issues.map((i) => i.message));
  }
  return parsed.data as Result;
}

export async function getConfig(): Promise<Config> {
  return getJson<Config>("/config");
}

export async function startAnalysis(uploadId: string, domain: Domain): Promise<StartAnalysisResponse> {
  const res = await fetch(`${API_BASE}/analyses`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify({ upload_id: uploadId, domain }),
  });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as StartAnalysisResponse;
}

export async function deleteAnalysis(analysisId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/analyses/${encodeURIComponent(analysisId)}`, { method: "DELETE" });
  if (!res.ok) throw await toApiError(res);
}

export async function deleteUpload(uploadId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/uploads/${encodeURIComponent(uploadId)}`, { method: "DELETE" });
  if (!res.ok) throw await toApiError(res);
}

/** XHR is used only because fetch cannot report upload progress or abort cleanly. */
export function uploadWithProgress(
  file: File,
  domain: Domain,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<FileProbe> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file, file.name);
    form.append("domain", domain);
    xhr.open("POST", `${API_BASE}/uploads`);
    xhr.responseType = "json";
    xhr.setRequestHeader("accept", "application/json");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress(1);
        resolve(xhr.response as FileProbe);
      } else {
        const body = xhr.response as { code?: string; detail?: string } | null;
        reject(
          new ApiError(
            xhr.status,
            body?.code ?? `http_${xhr.status}`,
            body?.detail ?? "The upload could not be processed.",
          ),
        );
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error", "The server could not be reached."));
    xhr.onabort = () => reject(new ApiError(0, "aborted", "The upload was cancelled."));
    signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(form);
  });
}
