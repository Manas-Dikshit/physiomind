import Link from "next/link";

import { buttonClass } from "@/components/ui/button";

export const metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-20 text-center sm:px-6">
      <p className="mono text-2xs uppercase tracking-[0.2em] text-faint">404</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight">This page does not exist.</h1>
      <p className="mt-3 text-md leading-relaxed text-muted">
        The address may be mistyped, or the analysis it pointed to has been deleted.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <Link href="/" className={buttonClass("primary", "md")}>
          Return home
        </Link>
        <Link href="/methods" className={buttonClass("secondary", "md")}>
          Methods
        </Link>
      </div>
    </div>
  );
}
