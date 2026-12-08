import Link from "next/link";

import { ThemeToggle } from "@/components/ui/theme-toggle";

const DOMAINS = [
  { href: "/cardio", label: "Cardio", accent: "var(--cardio)" },
  { href: "/pulmo", label: "Pulmo", accent: "var(--pulmo)" },
  { href: "/neuro", label: "Neuro", accent: "var(--neuro)" },
];

export function SiteHeader() {
  return (
    <header className="no-print sticky top-0 z-40 border-b border-line/80 bg-base/85 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-5 px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5 rounded-sm" aria-label="PhysioMind home">
          <svg width="26" height="18" viewBox="0 0 26 18" aria-hidden className="text-primary">
            <path
              d="M1 10h4l2-6 3 12 3-14 3 10 2-2h6"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span className="text-md font-semibold tracking-tight">PhysioMind</span>
        </Link>

        <nav aria-label="Domains" className="ml-2 hidden items-center gap-1 sm:flex">
          {DOMAINS.map((d) => (
            <Link
              key={d.href}
              href={d.href}
              className="group inline-flex h-9 items-center gap-2 rounded-sm px-2.5 text-sm text-muted hover:bg-raised hover:text-ink"
            >
              <span
                aria-hidden
                className="size-1.5 rounded-full opacity-70 group-hover:opacity-100"
                style={{ background: d.accent }}
              />
              {d.label}
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1">
          <nav aria-label="Reference" className="hidden items-center gap-1 md:flex">
            <Link href="/methods" className="inline-flex h-9 items-center rounded-sm px-2.5 text-sm text-muted hover:bg-raised hover:text-ink">
              Methods
            </Link>
            <Link href="/privacy" className="inline-flex h-9 items-center rounded-sm px-2.5 text-sm text-muted hover:bg-raised hover:text-ink">
              Privacy
            </Link>
          </nav>
          <ThemeToggle />
        </div>
      </div>

      <nav aria-label="Domains" className="flex gap-1 overflow-x-auto border-t border-line/60 px-4 pb-2 pt-1 sm:hidden">
        {DOMAINS.map((d) => (
          <Link
            key={d.href}
            href={d.href}
            className="inline-flex h-9 shrink-0 items-center gap-2 rounded-sm px-2 text-sm text-muted"
          >
            <span aria-hidden className="size-1.5 rounded-full" style={{ background: d.accent }} />
            {d.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
