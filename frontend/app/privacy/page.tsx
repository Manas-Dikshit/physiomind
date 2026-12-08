import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Privacy",
  description: "Retention, deletion and what is never stored.",
};

export default function PrivacyPage() {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
      <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Privacy</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Your recording stays yours</h1>
      <p className="mt-3 text-md leading-relaxed text-muted">
        The interface is built so that signal data has one path: browser to the analysis service. It
        does not pass through storage you did not ask for.
      </p>

      <div className="mt-8 space-y-4">
        <section className="rounded-lg border border-line bg-card p-5">
          <h2 className="text-md font-semibold">Retention</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            An upload is temporary by default. The server reports its retention window in the
            configuration; when it expires, the file and derived data are removed. Saving a report is
            an explicit opt-in, and only saved reports persist.
          </p>
        </section>

        <section className="rounded-lg border border-line bg-card p-5">
          <h2 className="text-md font-semibold">Deletion</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            Every analysis page and every probe offers “Delete now”. Deletion removes the file and
            anything derived from it immediately; there is no soft-delete queue to clean up later.
          </p>
        </section>

        <section className="rounded-lg border border-line bg-card p-5">
          <h2 className="text-md font-semibold">What is never stored</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-muted">
            <li>No signal data in localStorage, sessionStorage or IndexedDB.</li>
            <li>No signal data sent to analytics, advertising or any third-party service.</li>
            <li>No server logs containing file names or signal values.</li>
            <li>No account or email is required to run an analysis.</li>
          </ul>
        </section>

        <section className="rounded-lg border border-line bg-card p-5">
          <h2 className="text-md font-semibold">In the browser</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            The UI stores only transient view state, such as which tab is open or which evidence
            record is in the drawer. That state is discarded when the page closes. Theme preference is
            the only value kept, and it contains no health information.
          </p>
        </section>

        <p className="text-xs text-faint">
          This page describes the intended data path. Where the analysis service is not yet running,
          the development build serves generated fixtures locally and uploads never leave the machine.
        </p>
      </div>
    </div>
  );
}
