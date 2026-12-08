import { Panel, Skeleton } from "@/components/ui/panel";

export default function Loading() {
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-6" aria-busy="true" aria-label="Loading analysis">
      <div className="h-3 w-20 animate-pulse rounded-sm bg-raised" />
      <div className="mt-3 h-8 w-64 animate-pulse rounded-sm bg-raised" />
      <div className="mt-6 grid gap-4 lg:grid-cols-[1.15fr_1fr]">
        <Panel className="space-y-3 p-5">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-8 w-3/4" />
          <Skeleton className="h-8 w-2/3" />
        </Panel>
        <Panel className="space-y-3 p-5">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-12 w-full" />
        </Panel>
      </div>
    </div>
  );
}
