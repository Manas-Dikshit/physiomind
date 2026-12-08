import Link from "next/link";

import { MOCK_MODE } from "@/lib/env";

export function SiteFooter() {
  return (
    <footer className="no-print mt-20 border-t border-line/80 bg-raised/40">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:px-6 md:grid-cols-[1.4fr_1fr_1fr]">
        <div className="space-y-2">
          <p className="text-md font-semibold">PhysioMind</p>
          <p className="max-w-sm text-sm leading-relaxed text-muted">
            Research tool for reading one physiological recording. It reports signal properties,
            never a person&apos;s condition.
          </p>
          {MOCK_MODE ? (
            <p className="text-2xs text-warn">Development build · fixtures served by a local mock API</p>
          ) : null}
        </div>
        <nav aria-label="Analyse" className="space-y-2 text-sm">
          <p className="text-2xs font-semibold uppercase tracking-[0.12em] text-faint">Analyse</p>
          <Link className="block text-muted hover:text-ink" href="/cardio">CardioMind · ECG</Link>
          <Link className="block text-muted hover:text-ink" href="/pulmo">PulmoMind · respiratory</Link>
          <Link className="block text-muted hover:text-ink" href="/neuro">NeuroMind · EEG</Link>
        </nav>
        <nav aria-label="Reference" className="space-y-2 text-sm">
          <p className="text-2xs font-semibold uppercase tracking-[0.12em] text-faint">Reference</p>
          <Link className="block text-muted hover:text-ink" href="/methods">Methods &amp; validation</Link>
          <Link className="block text-muted hover:text-ink" href="/privacy">Privacy</Link>
          <Link className="block text-muted hover:text-ink" href="/about">About &amp; licences</Link>
        </nav>
      </div>
      <div className="border-t border-line/60">
        <p className="mx-auto max-w-6xl px-4 py-4 text-2xs text-faint sm:px-6">
          Not a medical device. Values are signal properties with stated evidence, not medical
          conclusions or advice.
        </p>
      </div>
    </footer>
  );
}
