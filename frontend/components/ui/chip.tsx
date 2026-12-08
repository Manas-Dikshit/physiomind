import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export function Chip({
  children,
  tone = "neutral",
  className,
  title,
}: {
  children: ReactNode;
  tone?: "neutral" | "warn" | "danger" | "ok" | "info";
  className?: string;
  title?: string;
}) {
  const tones = {
    neutral: "border-line text-muted",
    warn: "border-warn/40 text-warn",
    danger: "border-danger/40 text-danger",
    ok: "border-ok/40 text-ok",
    info: "border-primary/40 text-primary",
  } as const;
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-2xs font-medium tracking-wide",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("mono text-2xs text-muted", className)}>{children}</span>;
}
