"use client";

import { glossaryEntry } from "@/lib/glossary";
import { cn } from "@/lib/cn";
import { Tooltip } from "./tooltip";

/** Inline term with the plain-language definition on hover and focus. */
export function GlossaryTerm({ term, children }: { term: string; children?: React.ReactNode }) {
  const entry = glossaryEntry(term);
  if (!entry) return <>{children ?? term}</>;
  return (
    <Tooltip content={entry.definition}>
      <span
        tabIndex={0}
        className={cn(
          "cursor-help border-b border-dotted border-faint/70 text-ink decoration-dotted",
          "focus-visible:outline-2 focus-visible:outline-offset-2",
        )}
      >
        {children ?? entry.term}
      </span>
    </Tooltip>
  );
}
