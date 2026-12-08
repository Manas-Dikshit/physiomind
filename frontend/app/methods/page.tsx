import type { Metadata } from "next";
import Link from "next/link";

import { EvidenceLegend } from "@/components/evidence/evidence-legend";
import { GLOSSARY } from "@/lib/glossary";
import { DOMAIN_META } from "@/lib/domains";
import { SectionHeading } from "@/components/ui/panel";
import { buttonClass } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Methods and validation",
  description: "What is validated, what is provisional, and how evidence classes are enforced.",
};

const DOMAINS = ["cardio", "pulmo", "neuro"] as const;

export default function MethodsPage() {
  return (
    <div className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
      <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Reference</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Methods and validation</h1>
      <p className="mt-3 max-w-2xl text-md leading-relaxed text-muted">
        Stated plainly: what the engine has been checked against, what is still provisional, and how
        the interface refuses to overstate either.
      </p>

      <div className="mt-8 rounded-lg border border-warn/40 bg-warn/5 p-5">
        <h2 className="text-md font-semibold text-warn">Validation status: synthetic only</h2>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
          All parameters are currently validated against known-truth synthetic signals generated in
          the test suite. No real clinical recordings have been used for validation. Every threshold
          marked provisional is an engineering choice, not a calibrated value.
        </p>
        <p className="mt-2 text-xs text-muted">
          Do not treat any output as a medical finding. This is a research reporting tool.
        </p>
      </div>

      <div className="mt-10 space-y-8">
        <section>
          <SectionHeading eyebrow="Per domain" title="What each engine reports">
            The same schema and ranking apply. Coverage differs by what the signal can support.
          </SectionHeading>
          <dl className="mt-4 divide-y divide-line rounded-lg border border-line">
            {DOMAINS.map((d) => (
              <div key={d} className="grid gap-1 p-4 sm:grid-cols-[160px_1fr]">
                <dt className="text-sm font-medium">{DOMAIN_META[d].name}</dt>
                <dd className="text-sm text-muted">{DOMAIN_META[d].blurb}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section>
          <SectionHeading eyebrow="Evidence" title="Four classes, enforced at the boundary">
            A result that breaks these rules is rejected whole, with the failing rule shown. No
            partial result is rendered.
          </SectionHeading>
          <div className="mt-4">
            <EvidenceLegend compact />
          </div>
          <ul className="mt-4 list-disc space-y-1.5 pl-4 text-sm text-muted">
            <li>Unknown implies no value and no interval, and cannot be identifiable.</li>
            <li>Measured requires provenance.</li>
            <li>Estimated requires stated assumptions and an interval, or the no-interval-justified flag.</li>
            <li>Hypothesis carries no point interval.</li>
            <li>Findings are ranked 1..n and every linked parameter id resolves.</li>
            <li>Findings describe signal properties; clinical claims are rejected by the schema.</li>
          </ul>
        </section>

        <section>
          <SectionHeading eyebrow="Provisional" title="Thresholds not yet calibrated">
            The engine marks provisional choices in its own code. The interface repeats that status
            rather than presenting the numbers as established.
          </SectionHeading>
          <ul className="mt-4 space-y-2 text-sm text-muted">
            <li>Capability gates (minimum duration and sampling rate) are conservative engineering limits.</li>
            <li>Burst, peak and artefact thresholds are provisional until calibrated on real recordings.</li>
            <li>Intervals are percentile or analytic intervals; they describe uncertainty, not a guarantee.</li>
            <li>Predicted-value comparison is not offered: age, sex and height are not in the file.</li>
          </ul>
        </section>

        <section>
          <SectionHeading eyebrow="Glossary" title="Terms in plain language">
            The same definitions appear in tooltips throughout the interface.
          </SectionHeading>
          <dl className="mt-4 divide-y divide-line rounded-lg border border-line">
            {Object.entries(GLOSSARY)
              .filter(([key]) => key !== "clinical-claim")
              .map(([key, entry]) => (
                <div key={key} className="p-4">
                  <dt className="text-sm font-medium">{entry.term}</dt>
                  <dd className="mt-1 text-sm leading-relaxed text-muted">{entry.definition}</dd>
                </div>
              ))}
          </dl>
        </section>

        <section className="rounded-lg border border-line bg-card p-5">
          <h2 className="text-md font-semibold">What this interface never does</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-muted">
            <li>It does not compute, smooth, interpolate or rank. It formats and filters what the API returns.</li>
            <li>It does not animate a value or invent progress; stages come from the server stream.</li>
            <li>It does not render a failed validation block or a failed result.</li>
            <li>It does not store signal data in the browser or send it to a third party.</li>
          </ul>
          <Link href="/cardio" className={buttonClass("secondary", "md", "mt-4")}>
            Analyse a recording
          </Link>
        </section>
      </div>
    </div>
  );
}
