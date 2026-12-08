export default function Loading() {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-6" role="status" aria-live="polite">
      <div className="h-3 w-24 animate-pulse rounded-sm bg-raised" />
      <div className="mt-4 h-9 w-3/4 animate-pulse rounded-sm bg-raised" />
      <div className="mt-3 h-4 w-2/3 animate-pulse rounded-sm bg-raised" />
      <div className="mt-8 h-44 animate-pulse rounded-lg bg-raised" />
      <span className="sr-only">Preparing the upload workspace…</span>
    </div>
  );
}
