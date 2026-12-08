import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export function Panel({
  children,
  className,
  as: Tag = "section",
}: {
  children: ReactNode;
  className?: string;
  as?: "section" | "div" | "article";
}) {
  return (
    <Tag className={cn("rounded-lg border border-line bg-card hairline", className)}>
      {children}
    </Tag>
  );
}

export function SectionHeading({
  eyebrow,
  title,
  children,
  className,
}: {
  eyebrow?: string;
  title: string;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {eyebrow ? (
        <span className="text-2xs font-semibold uppercase tracking-[0.14em] text-faint">
          {eyebrow}
        </span>
      ) : null}
      <h2 className="text-xl font-semibold text-ink sm:text-2xl">{title}</h2>
      {children ? <p className="max-w-2xl text-base leading-relaxed text-muted">{children}</p> : null}
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-line/80 bg-raised/40 p-6">
      <p className="text-md font-medium text-ink">{title}</p>
      {children ? <div className="max-w-xl text-sm leading-relaxed text-muted">{children}</div> : null}
      {action}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-sm bg-line/50", className)} aria-hidden />;
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded-sm border border-line bg-raised px-1.5 py-0.5 text-2xs text-muted">
      {children}
    </kbd>
  );
}
