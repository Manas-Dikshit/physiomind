"use client";

import { ChevronDown, Search } from "lucide-react";
import { useMemo, useState } from "react";

import type { EvidenceStatus, Parameter, Provenance } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { EvidenceBadge, IdentifiabilityChip } from "@/components/evidence/evidence-badge";
import { Chip } from "@/components/ui/chip";
import { formatInterval, formatWithInterval } from "@/lib/format/number";
import { IntervalBar } from "./interval-bar";

type SortKey = "name" | "value" | "status";
const STATUS_RANK: Record<EvidenceStatus, number> = {
  measured: 0,
  estimated: 1,
  hypothesis: 2,
  unknown: 3,
};

export function ParameterTable({
  parameters,
  onEvidence,
}: {
  parameters: Parameter[];
  onEvidence: (p: Provenance) => void;
}) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"all" | EvidenceStatus>("all");
  const [sort, setSort] = useState<SortKey>("name");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return parameters
      .filter((p) => p.status !== "unknown")
      .filter((p) => status === "all" || p.status === status)
      .filter(
        (p) =>
          !q ||
          p.name.toLowerCase().includes(q) ||
          p.id.toLowerCase().includes(q) ||
          (p.unit ?? "").toLowerCase().includes(q),
      )
      .sort((a, b) => {
        if (sort === "value") {
          const av = typeof a.value === "number" ? a.value : Number.NEGATIVE_INFINITY;
          const bv = typeof b.value === "number" ? b.value : Number.NEGATIVE_INFINITY;
          return bv - av;
        }
        if (sort === "status") return STATUS_RANK[a.status] - STATUS_RANK[b.status];
        return a.name.localeCompare(b.name);
      });
  }, [parameters, query, status, sort]);

  function toggle(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div>
      <div className="flex flex-wrap items-end gap-3 pb-3">
        <label className="relative min-w-[200px] flex-1">
          <span className="mb-1 block text-2xs uppercase tracking-wider text-faint">Search parameters</span>
          <Search size={14} className="pointer-events-none absolute bottom-2.5 left-2.5 text-faint" aria-hidden />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Name, id or unit"
            className="h-9 w-full rounded-sm border border-line bg-raised pl-8 pr-2 text-sm text-ink placeholder:text-faint"
          />
        </label>
        <label>
          <span className="mb-1 block text-2xs uppercase tracking-wider text-faint">Class</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as typeof status)}
            className="h-9 rounded-sm border border-line bg-raised px-2 text-sm text-ink"
          >
            <option value="all">All known</option>
            <option value="measured">Measured</option>
            <option value="estimated">Estimated</option>
            <option value="hypothesis">Hypothesis</option>
          </select>
        </label>
        <label>
          <span className="mb-1 block text-2xs uppercase tracking-wider text-faint">Sort</span>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            className="h-9 rounded-sm border border-line bg-raised px-2 text-sm text-ink"
          >
            <option value="name">Name</option>
            <option value="value">Value</option>
            <option value="status">Evidence class</option>
          </select>
        </label>
      </div>

      <div className="scroll-x max-h-[68vh] rounded-lg border border-line">
        <table className="w-full min-w-[640px] text-left text-sm">
          <caption className="sr-only">Known parameters with evidence class, interval and provenance</caption>
          <thead className="sticky top-0 z-10 bg-card">
            <tr className="border-b border-line text-2xs uppercase tracking-wider text-faint">
              <th scope="col" className="px-3 py-2.5 font-medium">
                <button type="button" onClick={() => setSort("name")} className="hover:text-ink">
                  Parameter
                </button>
              </th>
              <th scope="col" className="px-3 py-2.5 font-medium">
                <button type="button" onClick={() => setSort("value")} className="hover:text-ink">
                  Value
                </button>
              </th>
              <th scope="col" className="hidden px-3 py-2.5 font-medium md:table-cell">
                Interval
              </th>
              <th scope="col" className="px-3 py-2.5 font-medium">
                <button type="button" onClick={() => setSort("status")} className="hover:text-ink">
                  Class
                </button>
              </th>
              <th scope="col" className="hidden px-3 py-2.5 font-medium lg:table-cell">
                Identifiability
              </th>
              <th scope="col" className="px-3 py-2.5 font-medium">
                <span className="sr-only">Expand</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => {
              const isOpen = expanded.has(p.id);
              const assumptions = [...new Set(p.evidence.flatMap((e) => e.assumptions))];
              return (
                <FragmentRow
                  key={p.id}
                  p={p}
                  open={isOpen}
                  assumptions={assumptions}
                  onToggle={() => toggle(p.id)}
                  onEvidence={onEvidence}
                />
              );
            })}
            {rows.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-3 py-8 text-center text-sm text-muted">
                  No known parameter matches this filter.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-2xs text-faint">
        Values are rounded to the precision their interval supports. Unknown parameters are listed
        separately below.
      </p>
    </div>
  );
}

function FragmentRow({
  p,
  open,
  assumptions,
  onToggle,
  onEvidence,
}: {
  p: Parameter;
  open: boolean;
  assumptions: string[];
  onToggle: () => void;
  onEvidence: (p: Provenance) => void;
}) {
  const intervalText = formatInterval(p.interval, p.unit);
  return (
    <>
      <tr id={`param-${p.id}`} className="border-b border-line/60 align-top hover:bg-raised/40">
        <td className="px-3 py-2.5">
          <span className="block text-ink">{p.name}</span>
          <span className="mono block text-2xs text-faint">{p.id}</span>
        </td>
        <td className="whitespace-nowrap px-3 py-2.5">
          <span className="num text-ink">
            {typeof p.value === "number"
              ? formatWithInterval(p.value, p.interval, p.unit)
              : formatWithInterval(p.value, p.interval, p.unit)}
          </span>
          {p.quality_flags.length ? (
            <span className="mt-1 flex flex-wrap gap-1">
              {p.quality_flags.map((f) => (
                <Chip key={f} tone={f === "no_interval_justified" ? "info" : "warn"}>
                  {f.replaceAll("_", " ")}
                </Chip>
              ))}
            </span>
          ) : null}
        </td>
        <td className="hidden px-3 py-2.5 md:table-cell">
          {typeof p.value === "number" && p.interval ? (
            <IntervalBar value={p.value} interval={p.interval} unit={p.unit} status={p.status} />
          ) : (
            <span className="text-2xs text-faint">{intervalText ?? "no interval reported"}</span>
          )}
        </td>
        <td className="px-3 py-2.5">
          <EvidenceBadge status={p.status} />
        </td>
        <td className="hidden px-3 py-2.5 lg:table-cell">
          <IdentifiabilityChip value={p.identifiability} />
        </td>
        <td className="px-3 py-2.5 text-right">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            aria-controls={`detail-${p.id}`}
            className="inline-flex size-7 items-center justify-center rounded-sm text-muted hover:bg-raised hover:text-ink"
            aria-label={open ? `Hide details for ${p.name}` : `Show details for ${p.name}`}
          >
            <ChevronDown size={14} className={cn("transition-transform", open && "rotate-180")} aria-hidden />
          </button>
        </td>
      </tr>
      {open ? (
        <tr id={`detail-${p.id}`} className="border-b border-line/60 bg-raised/30">
          <td colSpan={6} className="px-3 py-3">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <p className="text-2xs uppercase tracking-wider text-faint">Assumptions</p>
                {assumptions.length ? (
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted">
                    {assumptions.map((a) => <li key={a}>{a}</li>)}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-muted">None stated.</p>
                )}
              </div>
              <div>
                <p className="text-2xs uppercase tracking-wider text-faint">Limitations</p>
                {p.limitations.length ? (
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted">
                    {p.limitations.map((l) => <li key={l}>{l}</li>)}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-muted">None stated.</p>
                )}
              </div>
            </div>
            <div className="mt-3">
              <p className="text-2xs uppercase tracking-wider text-faint">Evidence</p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {p.evidence.map((e) => (
                  <button
                    key={e.evidence_id}
                    type="button"
                    onClick={() => onEvidence(e)}
                    className="mono rounded-sm border border-line px-1.5 py-0.5 text-2xs text-primary hover:bg-raised"
                  >
                    {e.evidence_id}
                  </button>
                ))}
              </div>
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}
