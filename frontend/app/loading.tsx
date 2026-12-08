export default function Loading() {
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-6" role="status" aria-live="polite">
      <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Loading</p>
      <div className="mt-4 h-8 w-2/3 animate-pulse rounded-sm bg-raised" />
      <div className="mt-3 h-4 w-1/2 animate-pulse rounded-sm bg-raised" />
      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <div className="h-40 animate-pulse rounded-lg bg-raised" />
        <div className="h-40 animate-pulse rounded-lg bg-raised" />
      </div>
      <span className="sr-only">Preparing this page…</span>
    </div>
  );
}
