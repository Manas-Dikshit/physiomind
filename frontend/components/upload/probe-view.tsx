"use client";

import {
  AlertTriangle,
  Ban,
  Check,
  FileWarning,
  Info,
  XCircle,
} from "lucide-react";
import Link from "next/link";

import type { FileProbe, FileState } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDuration, formatNumber } from "@/lib/format/number";
import { capabilityLabel, formatLabel, modalityLabel } from "@/lib/format/probe";
import { domainForModality, DOMAIN_META, isDomain } from "@/lib/domains";
import { Button, buttonClass } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Panel } from "@/components/ui/panel";

const STATE_META: Record<
  FileState,
  { title: string; body: string; icon: typeof Check; classes: string }
> = {
  valid: {
    title: "Ready to analyse",
    body: "The file was identified and at least one capability is supported.",
    icon: Check,
    classes: "border-ok/40 bg-ok/5 text-ok",
  },
  insufficient: {
    title: "Too little signal",
    body: "The file is real but does not meet the minimum duration or sampling rate for any capability. Analysis is not offered.",
    icon: AlertTriangle,
    classes: "border-warn/40 bg-warn/5 text-warn",
  },
  incomplete: {
    title: "Recording is incomplete",
    body: "Part of the file is missing. The intact portion can be analysed when it contains samples.",
    icon: FileWarning,
    classes: "border-warn/40 bg-warn/5 text-warn",
  },
  corrupted: {
    title: "File could not be read",
    body: "No analysis was attempted. The error code and detail are shown as reported.",
    icon: XCircle,
    classes: "border-danger/40 bg-danger/5 text-danger",
  },
  unsupported: {
    title: "Not analysable here",
    body: "This content is outside the supported formats, or it belongs to another signal domain. No analysis was attempted.",
    icon: Ban,
    classes: "border-danger/40 bg-danger/5 text-danger",
  },
};

function IssueIcon({ severity }: { severity: "info" | "warning" | "error" }) {
  if (severity === "error") return <XCircle size={14} className="mt-0.5 shrink-0 text-danger" aria-hidden />;
  if (severity === "warning") return <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warn" aria-hidden />;
  return <Info size={14} className="mt-0.5 shrink-0 text-primary" aria-hidden />;
}

export function ProbeView({
  probe,
  onStart,
  starting,
  startError,
  onReset,
}: {
  probe: FileProbe;
  onStart: () => void;
  starting: boolean;
  startError: string | null;
  onReset: () => void;
}) {
  const meta = STATE_META[probe.state];
  const Icon = meta.icon;
  const s = probe.summary;
  const canStart =
    probe.state === "valid" || (probe.state === "incomplete" && probe.summary !== null);
  const otherDomain = domainForModality(probe.detected_modality);

  return (
    <div className="space-y-4">
      <Panel className={cn("border p-4 sm:p-5", meta.classes)}>
        <div className="flex items-start gap-3">
          <Icon size={20} className="mt-0.5 shrink-0" aria-hidden />
          <div className="min-w-0">
            <h2 className="text-md font-semibold text-ink">{meta.title}</h2>
            <p className="mt-1 max-w-2xl text-sm leading-relaxed text-muted">{meta.body}</p>
            {probe.state === "incomplete" && probe.summary === null ? (
              <p className="mt-2 text-sm text-warn">
                No samples are present in this file, so the intact portion is empty. Supply the
                companion sample file to continue.
              </p>
            ) : null}
          </div>
        </div>
      </Panel>

      <Panel className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
          <div>
            <span className="text-2xs uppercase tracking-wider text-faint">Detected</span>
            <p className="font-medium">{formatLabel(probe.detected_format)}</p>
          </div>
          <div>
            <span className="text-2xs uppercase tracking-wider text-faint">Declared extension</span>
            <p className="mono text-sm">{probe.declared_extension ?? "none"}</p>
          </div>
          <div>
            <span className="text-2xs uppercase tracking-wider text-faint">Signal type</span>
            <p className="font-medium">{modalityLabel(probe.detected_modality)}</p>
          </div>
          <div>
            <span className="text-2xs uppercase tracking-wider text-faint">Domain match</span>
            <p className="font-medium">{probe.domain_match.replaceAll("_", " ")}</p>
          </div>
        </div>

        {probe.extension_mismatch ? (
          <p className="mt-4 rounded-md border border-warn/30 bg-warn/5 px-3 py-2 text-sm text-warn">
            Detected as {formatLabel(probe.detected_format)} although the file was named{" "}
            <span className="mono">{probe.declared_extension}</span>. The content was used; the
            extension was ignored.
          </p>
        ) : null}

        {probe.domain_match === "wrong_domain" && otherDomain && isDomain(otherDomain) ? (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-md border border-line bg-raised/60 px-3 py-2 text-sm">
            <span className="text-muted">
              This looks like {modalityLabel(probe.detected_modality)} content. Analyse it in the
              matching domain instead.
            </span>
            <Link href={`/${otherDomain}`} className={buttonClass("secondary", "sm")}>
              Switch to {DOMAIN_META[otherDomain].name}
            </Link>
          </div>
        ) : null}
      </Panel>

      {s ? (
        <Panel className="p-4 sm:p-5">
          <h3 className="text-sm font-semibold">Signal summary</h3>
          <dl className="mt-3 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <dt className="text-2xs uppercase tracking-wider text-faint">Channels</dt>
              <dd className="num mt-0.5 text-md">{s.n_channels}</dd>
            </div>
            <div>
              <dt className="text-2xs uppercase tracking-wider text-faint">Sampling rate</dt>
              <dd className="num mt-0.5 text-md">
                {s.fs_hz === null ? "mixed / unknown" : `${formatNumber(s.fs_hz)} Hz`}
              </dd>
            </div>
            <div>
              <dt className="text-2xs uppercase tracking-wider text-faint">Duration</dt>
              <dd className="num mt-0.5 text-md">{formatDuration(s.duration_s)}</dd>
            </div>
            <div>
              <dt className="text-2xs uppercase tracking-wider text-faint">Samples</dt>
              <dd className="num mt-0.5 text-md">
                {s.n_samples_per_channel.length
                  ? formatNumber(s.n_samples_per_channel[0])
                  : "Unknown"}
              </dd>
            </div>
          </dl>

          <div className="mt-4 border-t border-line/70 pt-3">
            <p className="text-2xs uppercase tracking-wider text-faint">Channel labels</p>
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {s.channel_labels.map((label, i) => (
                <li key={`${label}-${i}`}>
                  <Chip>
                    <span className="mono">{label || `channel ${i + 1}`}</span>
                    {s.units[i] ? <span className="text-faint">· {s.units[i]}</span> : null}
                  </Chip>
                </li>
              ))}
            </ul>
          </div>
        </Panel>
      ) : null}

      <Panel className="p-4 sm:p-5">
        <h3 className="text-sm font-semibold">Capability checklist</h3>
        <p className="mt-1 text-xs text-muted">
          Checked before analysis. Unsupported capabilities are not attempted.
        </p>
        {probe.sufficiency.length ? (
          <ul className="mt-3 divide-y divide-line/60">
            {probe.sufficiency.map((c) => (
              <li key={c.capability} className="flex items-start gap-3 py-2.5">
                <span
                  aria-hidden
                  className={cn(
                    "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border",
                    c.supported ? "border-ok/40 text-ok" : "border-line text-faint",
                  )}
                >
                  {c.supported ? <Check size={12} /> : <span className="block size-2 rounded-full border border-current" />}
                </span>
                <div>
                  <p className="text-sm text-ink">{capabilityLabel(c.capability)}</p>
                  <p className="text-xs text-muted">
                    {c.supported ? "Supported by this recording." : c.reason}
                  </p>
                </div>
                <span className="ml-auto shrink-0 text-2xs text-faint">
                  {c.supported ? "supported" : "not attempted"}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm text-muted">
            No capability checks were reported for this file state.
          </p>
        )}
      </Panel>

      {probe.issues.length ? (
        <Panel className="p-4 sm:p-5">
          <h3 className="text-sm font-semibold">Issues reported by the server</h3>
          <ul className="mt-3 space-y-2.5">
            {probe.issues.map((issue, i) => (
              <li key={`${issue.code}-${i}`} className="flex items-start gap-2.5">
                <IssueIcon severity={issue.severity} />
                <div>
                  <p className="mono text-2xs text-faint">{issue.code}</p>
                  <p className="text-sm text-muted">{issue.detail}</p>
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          size="md"
          onClick={onStart}
          disabled={!canStart || starting}
          title={canStart ? undefined : "This file state does not permit analysis."}
        >
          {starting ? "Starting…" : "Start analysis"}
        </Button>
        <Button variant="ghost" size="md" onClick={onReset}>
          Choose another file
        </Button>
        <p className="text-2xs text-faint">
          {canStart
            ? "Analysis reads only the intact portion when the file is incomplete."
            : "No analysis is offered for this file state."}
        </p>
      </div>

      {startError ? (
        <p role="alert" className="rounded-md border border-danger/40 bg-danger/5 px-3 py-2 text-sm text-danger">
          {startError}
        </p>
      ) : null}
    </div>
  );
}
