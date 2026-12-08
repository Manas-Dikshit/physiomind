"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ApiError } from "@/lib/api/client";
import type { Domain, FileProbe } from "@/lib/api/types";
import { DOMAIN_META } from "@/lib/domains";
import { MOCK_MODE } from "@/lib/env";
import manifest from "@/fixtures/manifest.json";
import { useDeleteUpload, useStartAnalysis, useUpload } from "@/lib/api/hooks";
import { useOnline } from "@/lib/use-online";
import { UploadZone } from "./upload-zone";
import { ProbeView } from "./probe-view";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "aborted") return "";
    if (error.code === "network_error") {
      return "The server could not be reached. Check the connection and try again.";
    }
    return `Upload failed: ${error.detail} (${error.code})`;
  }
  return "Upload failed for an unexpected reason. No analysis was started.";
}

export function UploadScreen({ domain }: { domain: Domain }) {
  const meta = DOMAIN_META[domain];
  const router = useRouter();
  const online = useOnline();
  const upload = useUpload(domain);
  const start = useStartAnalysis(domain);
  const del = useDeleteUpload();
  const abortRef = useRef<AbortController | null>(null);
  const [probe, setProbe] = useState<FileProbe | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const demoCases = (manifest as { id: string; domain: string; mockFile: string; description: string; state: string }[])
    .filter((f) => f.domain === domain);

  function handleFile(file: File) {
    setError(null);
    setStartError(null);
    setProbe(null);
    setFileName(file.name);
    const controller = new AbortController();
    abortRef.current = controller;
    upload.mutate(
      { file, signal: controller.signal },
      {
        onSuccess: (p) => setProbe(p),
        onError: (e) => {
          const message = describeError(e);
          if (message) setError(message);
        },
      },
    );
  }

  function handleDemo(mockFile: string) {
    handleFile(new File([new Uint8Array([1])], mockFile));
  }

  function handleReset() {
    setProbe(null);
    setError(null);
    setStartError(null);
    setFileName(null);
  }

  function handleStart() {
    if (!probe) return;
    setStarting(true);
    setStartError(null);
    start.mutate(probe.upload_id, {
      onSuccess: (r) => router.push(`/analysis/${r.analysis_id}`),
      onError: (e) => {
        setStarting(false);
        setStartError(
          e instanceof ApiError
            ? `${e.detail} (${e.code})`
            : "The analysis could not be started. Nothing was changed.",
        );
      },
    });
  }

  function handleDelete() {
    if (!probe) return;
    setError(null);
    del.mutate(probe.upload_id, {
      onSuccess: () => {
        handleReset();
        router.refresh();
      },
      onError: () => setError("The upload could not be deleted. Nothing was changed."),
    });
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="flex items-center gap-2 text-2xs font-semibold uppercase tracking-[0.14em] text-faint">
        <span aria-hidden className="size-1.5 rounded-full" style={{ background: meta.accent }} />
        {meta.name}
        <span className="text-line">/</span>
        <span>{meta.signal}</span>
      </div>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Upload one recording</h1>
      <p className="mt-3 max-w-2xl text-md leading-relaxed text-muted">{meta.blurb}</p>
      <p className="mt-1 text-xs text-faint">Reads {meta.formats}.</p>

      {!online ? (
        <p role="status" className="mt-4 rounded-md border border-warn/40 bg-warn/5 px-4 py-2 text-sm text-warn">
          You are offline. Uploading needs a connection; nothing is queued in the browser.
        </p>
      ) : null}

      <div className="mt-8 space-y-4">
        {probe ? (
          <ProbeView
            probe={probe}
            onStart={handleStart}
            starting={starting}
            startError={startError}
            onReset={handleReset}
          />
        ) : (
          <UploadZone
            onFile={handleFile}
            busy={upload.isPending}
            progress={upload.progress}
            fileName={fileName}
            disabled={starting}
            onCancel={() => abortRef.current?.abort()}
          />
        )}

        {error ? (
          <div role="alert" className="rounded-md border border-danger/40 bg-danger/5 px-4 py-3 text-sm text-danger">
            {error}
          </div>
        ) : null}

        {probe ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-raised/40 px-4 py-3">
            <div>
              <p className="text-sm text-ink">This upload is temporary.</p>
              <p className="text-xs text-muted">
                Delete it now to remove the file and anything derived from it.
              </p>
            </div>
            <Button variant="danger" size="sm" onClick={handleDelete} disabled={del.isPending}>
              Delete now
            </Button>
          </div>
        ) : null}

        {MOCK_MODE ? (
          <Panel className="p-4">
            <details>
              <summary className="cursor-pointer text-sm font-medium text-muted hover:text-ink">
                Development fixtures for this domain
              </summary>
              <p className="mt-2 text-xs text-muted">
                Generated by the backend on synthetic files. Choosing one uploads a file with that
                name; the mock API returns the matching real probe and result.
              </p>
              <ul className="mt-3 flex flex-wrap gap-2">
                {demoCases.map((c) => (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => handleDemo(c.mockFile)}
                      className="rounded-sm border border-line bg-card px-2.5 py-1.5 text-left text-xs text-muted hover:border-muted/60 hover:text-ink"
                      title={c.mockFile}
                    >
                      {c.description}
                      <span className="ml-2 text-2xs text-faint">{c.state}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          </Panel>
        ) : null}
      </div>

      <p className="mt-6 text-2xs leading-relaxed text-faint">
        First the server identifies and validates the file, then exposes a capability checklist.
        Analysis starts only from that probe. Nothing is written to browser storage.
      </p>
    </div>
  );
}
