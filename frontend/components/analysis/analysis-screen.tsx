"use client";

import * as Tabs from "@radix-ui/react-tabs";
import { AlertTriangle, ArrowLeft, RefreshCw, ShieldAlert, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useDeleteAnalysis, useResult } from "@/lib/api/hooks";
import { ApiError, IntegrityError } from "@/lib/api/client";
import { DOMAIN_META } from "@/lib/domains";
import { formatLabel } from "@/lib/format/probe";
import { useAnalysisEvents } from "@/lib/sse/use-analysis-events";
import type { AnalysisTab } from "@/lib/tabs";
import { useEvidenceDrawer } from "@/lib/store";
import { useOnline } from "@/lib/use-online";
import { StageTimeline } from "./stage-timeline";
import { Overview } from "./overview";
import { ProvenanceDrawer } from "@/components/evidence/provenance-drawer";
import { ParameterTable } from "@/components/results/parameter-table";
import { UnknownSection } from "@/components/results/unknown-section";
import { FindingQueue } from "@/components/results/finding-queue";
import { EvidenceTable } from "@/components/results/evidence-table";
import { IdentifiabilityMatrix } from "@/components/results/identifiability-matrix";
import { Button, buttonClass } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { EmptyState, Panel, Skeleton } from "@/components/ui/panel";
import { cn } from "@/lib/cn";
import { GlossaryTerm } from "@/components/ui/glossary-term";

const TAB_LABEL: Record<AnalysisTab, string> = {
  overview: "Overview",
  parameters: "Parameters",
  findings: "Findings",
  evidence: "Evidence",
  uncertainty: "Uncertainty",
  report: "Report",
};

export function AnalysisScreen({ analysisId }: { analysisId: string }) {
  const router = useRouter();
  const online = useOnline();
  const events = useAnalysisEvents(analysisId, true);
  const query = useResult(analysisId);
  const del = useDeleteAnalysis();
  const openEvidence = useEvidenceDrawer((s) => s.open);
  const [tab, setTab] = useState<AnalysisTab>("overview");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const result = query.data;

  const unknowns = result?.parameters.filter((p) => p.status === "unknown") ?? [];
  const counts: Record<AnalysisTab, number | null> = {
    overview: null,
    parameters: result ? result.parameters.length : null,
    findings: result ? result.findings.length : null,
    evidence: result
      ? new Set(result.parameters.flatMap((p) => p.evidence.map((e) => e.evidence_id))).size
      : null,
    uncertainty: result ? result.inverse.unidentifiable.length + result.inverse.coupled.length : null,
    report: null,
  };

  function handleDelete() {
    setDeleteError(null);
    del.mutate(analysisId, {
      onSuccess: () => router.push(result ? `/${result.domain}` : "/"),
      onError: () => setDeleteError("The analysis could not be deleted. Nothing was changed."),
    });
  }

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      {!online ? (
        <div role="status" className="mb-4 rounded-md border border-warn/40 bg-warn/5 px-4 py-2 text-sm text-warn">
          You are offline. The last loaded result remains readable; no new data will arrive.
        </div>
      ) : null}

      {deleteError ? (
        <p role="alert" className="mb-4 rounded-md border border-danger/40 bg-danger/5 px-4 py-2 text-sm text-danger">
          {deleteError}
        </p>
      ) : null}

      <header className="mb-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <Link
              href={result ? `/${result.domain}` : "/"}
              className="inline-flex items-center gap-1 text-2xs text-muted hover:text-ink"
            >
              <ArrowLeft size={12} aria-hidden /> Back to upload
            </Link>
            <h1 className="mt-2 flex flex-wrap items-center gap-2 text-2xl font-semibold tracking-tight">
              {result ? `${DOMAIN_META[result.domain].name} analysis` : "Analysis"}
              <span className="mono text-xs text-faint">{analysisId}</span>
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
              {result ? (
                <>
                  <span>Format: {formatLabel(result.file.detected_format)}</span>
                  <span>Engine v{result.engine_version}</span>
                  <span className="num">Seed {result.seed}</span>
                  <span className="inline-flex items-center gap-1">
                    Input <span className="mono text-2xs text-faint">{result.input_sha256.slice(0, 12)}</span>
                    <CopyButton value={result.input_sha256} label="Copy hash" />
                  </span>
                </>
              ) : (
                <span>Loading result metadata…</span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {confirmDelete ? (
              <>
                <span className="text-2xs text-danger">Delete the analysis and its data?</span>
                <Button variant="danger" size="sm" onClick={handleDelete} disabled={del.isPending}>
                  {del.isPending ? "Deleting…" : "Yes, delete"}
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(false)}>
                  Keep
                </Button>
              </>
            ) : (
              <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                <Trash2 size={13} aria-hidden /> Delete analysis
              </Button>
            )}
          </div>
        </div>
      </header>

      <StageTimeline
        stages={events.stages}
        connected={events.connected}
        transportError={events.transportError}
        mocked={events.mocked}
      />

      <div className="mt-5">
        {query.isLoading ? <LoadingSkeleton /> : null}

        {query.isError ? (
          query.error instanceof IntegrityError ? (
            <IntegrityFailure error={query.error} onRetry={() => query.refetch()} />
          ) : (
            <ResultUnavailable error={query.error} onRetry={() => query.refetch()} />
          )
        ) : null}

        {result ? (
          <Tabs.Root value={tab} onValueChange={(v) => setTab(v as AnalysisTab)}>
            <Tabs.List
              aria-label="Analysis sections"
              className="scroll-x flex gap-1 border-b border-line"
            >
              {(Object.keys(TAB_LABEL) as AnalysisTab[]).map((key) => (
                <Tabs.Trigger
                  key={key}
                  value={key}
                  className={cn(
                    "relative -mb-px shrink-0 border-b-2 border-transparent px-3 py-2.5 text-sm text-muted",
                    "hover:text-ink data-[state=active]:border-primary data-[state=active]:text-ink",
                  )}
                >
                  {TAB_LABEL[key]}
                  {counts[key] !== null ? (
                    <span className="num ml-1.5 text-2xs text-faint">{counts[key]}</span>
                  ) : null}
                </Tabs.Trigger>
              ))}
            </Tabs.List>

            <Tabs.Content value="overview" className="pt-5 focus:outline-none">
              <Overview result={result} onTab={setTab} />
            </Tabs.Content>

            <Tabs.Content value="parameters" className="space-y-6 pt-5 focus:outline-none">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-md font-semibold">Parameters</h2>
                <p className="text-2xs text-faint">
                  {result.parameters.length - unknowns.length} known · {unknowns.length} unknown
                </p>
              </div>
              <ParameterTable parameters={result.parameters} onEvidence={openEvidence} />
              <UnknownSection parameters={unknowns} />
            </Tabs.Content>

            <Tabs.Content value="findings" className="pt-5 focus:outline-none">
              <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-md font-semibold">Finding priority queue</h2>
                <p className="text-2xs text-faint">
                  Ordered by the weighted criterion score. Unknown criteria lower coverage, not the score.
                </p>
              </div>
              <FindingQueue findings={result.findings} parameters={result.parameters} onEvidence={openEvidence} />
            </Tabs.Content>

            <Tabs.Content value="evidence" className="pt-5 focus:outline-none">
              <div className="mb-4">
                <h2 className="text-md font-semibold">Provenance</h2>
                <p className="mt-1 text-xs text-muted">
                  Every parameter and finding points back to the algorithm, inputs and assumptions that
                  produced it.
                </p>
              </div>
              <EvidenceTable result={result} onEvidence={openEvidence} />
            </Tabs.Content>

            <Tabs.Content value="uncertainty" className="pt-5 focus:outline-none">
              <div className="mb-4">
                <h2 className="text-md font-semibold">Uncertainty and the inverse problem</h2>
                <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
                  <GlossaryTerm term="identifiability">Identifiability</GlossaryTerm> is decided before
                  any value is reported. These lists are the engine&apos;s own classification of this
                  result.
                </p>
              </div>
              <IdentifiabilityMatrix inverse={result.inverse} parameters={result.parameters} />
            </Tabs.Content>

            <Tabs.Content value="report" className="pt-5 focus:outline-none">
              <EmptyState
                title="The report service is not connected in this build."
                action={
                  <div className="flex flex-wrap gap-2">
                    <Link href={`/report/${encodeURIComponent(analysisId)}`} className={buttonClass("secondary", "sm")}>
                      Open the report placeholder
                    </Link>
                    <Link href="/methods" className={buttonClass("ghost", "sm")}>
                      How reports are validated
                    </Link>
                  </div>
                }
              >
                When connected, the report resolves numbers from this validated result and cites each
                one. The language model never supplies or alters a value, and a block that fails
                validation is not rendered.
              </EmptyState>
            </Tabs.Content>
          </Tabs.Root>
        ) : null}
      </div>

      <ProvenanceDrawer />
    </div>
  );
}

function LoadingSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading analysis">
      <div className="grid gap-4 lg:grid-cols-[1.15fr_1fr]">
        <Panel className="space-y-3 p-5">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-8 w-3/4" />
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-8 w-1/2" />
        </Panel>
        <Panel className="space-y-3 p-5">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </Panel>
      </div>
    </div>
  );
}

function IntegrityFailure({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const issues = error instanceof IntegrityError ? error.issues : [error.message];
  return (
    <Panel className="border-danger/40 p-5">
      <div className="flex items-start gap-3">
        <ShieldAlert size={20} className="mt-0.5 text-danger" aria-hidden />
        <div>
          <h2 className="text-md font-semibold text-danger">Result failed integrity checks</h2>
          <p className="mt-1 text-sm text-muted">
            The payload does not satisfy the shared evidence invariants. No partial data is shown.
          </p>
          <ul className="mt-3 list-disc space-y-1 pl-4 text-xs text-danger">
            {issues.map((issue) => <li key={issue}>{issue}</li>)}
          </ul>
          <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}>
            <RefreshCw size={13} aria-hidden /> Re-request the result
          </Button>
        </div>
      </div>
    </Panel>
  );
}

function ResultUnavailable({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const code = error instanceof ApiError ? error.code : null;
  const detail =
    error instanceof ApiError
      ? error.detail
      : "The result could not be loaded. The pipeline may still be running.";
  return (
    <Panel className="p-5">
      <div className="flex items-start gap-3">
        <AlertTriangle size={20} className="mt-0.5 text-warn" aria-hidden />
        <div>
          <h2 className="text-md font-semibold">
            {code === "result_not_ready" ? "The result is not ready yet." : "The result is unavailable."}
          </h2>
          <p className="mt-1 max-w-xl text-sm text-muted">{detail}</p>
          {code ? <p className="mono mt-2 text-2xs text-faint">{code}</p> : null}
          <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}>
            <RefreshCw size={13} aria-hidden /> Check again
          </Button>
        </div>
      </div>
    </Panel>
  );
}
