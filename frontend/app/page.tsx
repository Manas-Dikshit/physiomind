import Link from "next/link";

import { DomainCard } from "@/components/domain-card";
import { EvidenceLegend } from "@/components/evidence/evidence-legend";
import { HeroTraces } from "@/components/fx/hero-traces";
import { Reveal } from "@/components/fx/reveal";
import { Stepper } from "@/components/stepper";
import { SectionHeading } from "@/components/ui/panel";
import { buttonClass } from "@/components/ui/button";
import type { Domain } from "@/lib/api/types";

const DOMAINS: Domain[] = ["cardio", "pulmo", "neuro"];

export default function HomePage() {
  return (
    <>
      <section className="relative isolate overflow-hidden border-b border-line/70">
        <div aria-hidden className="pillar" />
        <div aria-hidden className="dot-grid absolute inset-0 opacity-40" />
        <HeroTraces />

        <div className="relative mx-auto max-w-6xl px-4 pb-28 pt-16 sm:px-6 sm:pb-36 sm:pt-24">
          <Reveal>
            <p className="inline-flex items-center gap-2 text-2xs font-semibold uppercase tracking-[0.16em] text-muted">
              <span aria-hidden className="size-1.5 rounded-full bg-primary" />
              Scientific signal analysis · evidence first
            </p>
          </Reveal>

          <Reveal delay={0.06}>
            <h1 className="mt-6 max-w-3xl text-4xl font-semibold leading-[1.06] tracking-tight sm:text-5xl">
              Recover what one signal can reveal —
              <span className="text-muted"> and know what it cannot.</span>
            </h1>
          </Reveal>

          <Reveal delay={0.12}>
            <p className="mt-6 max-w-xl text-md leading-relaxed text-muted">
              Upload one ECG, respiratory or EEG recording. PhysioMind reports measured, estimated,
              hypothesised and unknown results, each with its evidence, interval and the conditions
              that would change it.
            </p>
          </Reveal>

          <Reveal delay={0.18}>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/cardio" className={buttonClass("primary", "md")}>
                Analyse a recording
              </Link>
              <Link href="/methods" className={buttonClass("secondary", "md")}>
                How the evidence works
              </Link>
            </div>
          </Reveal>

          <Reveal delay={0.24}>
            <p className="mt-8 text-2xs text-faint">
              No account. Files are deleted after analysis unless you save a report. Nothing is
              written to browser storage.
            </p>
          </Reveal>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <Reveal>
          <SectionHeading eyebrow="Domains" title="Three signals. One reporting standard.">
            The same schema, ranking and evidence rules apply to every recording. What differs is
            what each signal can physically support.
          </SectionHeading>
        </Reveal>
        <div className="mt-8 grid gap-4 lg:grid-cols-3">
          {DOMAINS.map((d, i) => (
            <Reveal key={d} delay={i * 0.06}>
              <DomainCard domain={d} />
            </Reveal>
          ))}
        </div>
      </section>

      <section className="border-y border-line/70 bg-raised/30">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <Reveal>
            <SectionHeading eyebrow="Workflow" title="Probe, then analyse. Never the other way round.">
              The recording is checked before any parameter is attempted, so an unsupported or
              truncated file fails honestly and early.
            </SectionHeading>
          </Reveal>
          <div className="mt-8">
            <Reveal delay={0.06}>
              <Stepper />
            </Reveal>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <Reveal>
          <SectionHeading eyebrow="Evidence classes" title="Four answers, never a placeholder dash.">
            Unknown is designed as a result with a reason and a route to resolution, not hidden in a
            footnote. Shape, label and colour all encode the class.
          </SectionHeading>
        </Reveal>
        <div className="mt-8">
          <Reveal delay={0.06}>
            <EvidenceLegend />
          </Reveal>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
        <Reveal>
          <div className="grid gap-8 rounded-lg border border-line bg-card p-6 sm:p-8 lg:grid-cols-[1.3fr_1fr] lg:items-center">
            <div>
              <h2 className="text-xl font-semibold">An honest limit, stated up front.</h2>
              <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted">
                Some quantities are not recoverable from a single surface recording: source
                locations, unmeasured volumes, quantities that only appear in combination. PhysioMind
                lists them as unidentifiable rather than guessing.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 lg:justify-end">
              <Link href="/methods" className={buttonClass("secondary", "md")}>
                Read methods and validation
              </Link>
              <Link href="/privacy" className={buttonClass("ghost", "md")}>
                Privacy
              </Link>
            </div>
          </div>
        </Reveal>
      </section>

      <section className="border-t border-line/70 bg-raised/40">
        <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="max-w-2xl text-sm leading-relaxed text-muted">
              <span className="font-medium text-ink">Privacy by default.</span> Signal data never
              touches localStorage, IndexedDB or a third-party service. Delete any analysis on the
              spot.
            </p>
            <p className="mono text-2xs text-faint">engine 0.4.0 · schema enforced at the boundary</p>
          </div>
        </div>
      </section>
    </>
  );
}
