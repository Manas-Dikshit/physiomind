import Link from "next/link";

import { buttonClass } from "@/components/ui/button";

export const metadata = { title: "Report unavailable" };

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-12 sm:px-6 sm:py-16">
      <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Report</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">
        Report generation is not connected in this build.
      </h1>
      <p className="mt-3 max-w-2xl text-md leading-relaxed text-muted">
        The analysis <span className="mono text-sm text-ink">{id}</span> is intact. The report
        service needs a validated result from the API and a rendering step that has not been
        implemented yet, so nothing is produced rather than a placeholder.
      </p>

      <div className="mt-6 rounded-lg border border-line bg-card p-5">
        <h2 className="text-sm font-semibold">What a report will contain</h2>
        <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-muted">
          <li>Only numbers resolved from this validated result, each with class, unit and interval.</li>
          <li>Every statement cites an evidence id; a block that fails validation is not rendered.</li>
          <li>Unknown results keep their reason and the conditions that would resolve them.</li>
        </ul>
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <Link href={`/analysis/${encodeURIComponent(id)}`} className={buttonClass("primary", "md")}>
          Open the analysis instead
        </Link>
        <Link href="/methods" className={buttonClass("secondary", "md")}>
          How results are validated
        </Link>
      </div>
    </div>
  );
}
