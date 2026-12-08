"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { useEvidenceDrawer } from "@/lib/store";
import { formatNumber } from "@/lib/format/number";
import { CopyButton } from "@/components/ui/copy-button";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-2xs font-semibold uppercase tracking-wider text-faint">{label}</dt>
      <dd className="mt-1 text-sm leading-relaxed text-ink">{children}</dd>
    </div>
  );
}

export function ProvenanceDrawer() {
  const { evidence, close } = useEvidenceDrawer();
  return (
    <Dialog.Root open={!!evidence} onOpenChange={(open) => !open && close()}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/55" />
        <Dialog.Content className="drawer-in fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-line bg-raised shadow-2xl">
          {evidence ? (
            <>
              <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
                <div className="min-w-0">
                  <Dialog.Title className="text-sm font-semibold">Evidence record</Dialog.Title>
                  <Dialog.Description className="mono mt-1 truncate text-2xs text-faint">
                    {evidence.evidence_id}
                  </Dialog.Description>
                </div>
                <div className="flex items-center gap-1">
                  <CopyButton value={evidence.evidence_id} label="Copy id" />
                  <Dialog.Close
                    className="grid size-8 place-items-center rounded-sm text-muted hover:bg-card hover:text-ink"
                    aria-label="Close evidence record"
                  >
                    <X size={15} aria-hidden />
                  </Dialog.Close>
                </div>
              </div>

              <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
                <dl className="space-y-4">
                  <Field label="Algorithm">
                    {evidence.algorithm}{" "}
                    <span className="mono text-2xs text-muted">v{evidence.algorithm_version}</span>
                  </Field>
                  <Field label="Inputs">
                    {evidence.inputs.length ? (
                      <ul className="flex flex-wrap gap-1.5">
                        {evidence.inputs.map((input) => (
                          <li key={input} className="mono rounded-sm border border-line px-1.5 py-0.5 text-2xs text-muted">
                            {input}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-muted">Not stated.</span>
                    )}
                  </Field>
                  <Field label="Segment">
                    {evidence.segment
                      ? `${formatNumber(evidence.segment[0], 2)} s to ${formatNumber(evidence.segment[1], 2)} s`
                      : "Whole recording"}
                  </Field>
                  <Field label="Observations">
                    {evidence.n_observations === null ? "Not stated" : formatNumber(evidence.n_observations)}
                  </Field>
                  <Field label="Assumptions">
                    {evidence.assumptions.length ? (
                      <ul className="list-disc space-y-1 pl-4 text-muted">
                        {evidence.assumptions.map((a) => <li key={a}>{a}</li>)}
                      </ul>
                    ) : (
                      <span className="text-muted">None stated.</span>
                    )}
                  </Field>
                  <Field label="Code reference">
                    <span className="mono break-all text-xs text-muted">{evidence.code_ref || "Not provided"}</span>
                  </Field>
                </dl>
              </div>

              <p className="border-t border-line px-5 py-3 text-2xs text-faint">
                Provenance ids are issued in sequence by the engine ledger and are stable within a
                result.
              </p>
            </>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
