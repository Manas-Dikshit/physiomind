"use client";

import { motion, useReducedMotion } from "motion/react";

const TRACES = [
  {
    d: "M0 74 H64 L72 74 L80 38 L89 100 L98 74 H150 L158 74 L166 64 L174 74 H236 L244 74 L252 30 L261 104 L270 74 H330",
    color: "var(--cardio)",
    delay: 0,
    width: 1.6,
  },
  {
    d: "M356 104 C392 96, 438 54, 470 40 C500 27, 536 30, 548 52 C560 76, 528 96, 494 100 C460 104, 420 98, 396 86 C378 77, 362 88, 356 104",
    color: "var(--pulmo)",
    delay: 0.25,
    width: 1.4,
  },
  {
    d: "M0 138 C10 132, 16 144, 26 138 C36 132, 42 144, 52 138 C62 132, 68 144, 78 138 C88 132, 94 144, 104 138 C114 132, 120 144, 130 138 C140 132, 146 144, 156 138",
    color: "var(--neuro)",
    delay: 0.5,
    width: 1.2,
  },
];

/** One-time drawing of abstract signal traces; purely decorative. */
export function HeroTraces() {
  const reduce = useReducedMotion();
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-[46%] overflow-hidden">
      <svg
        viewBox="0 0 640 160"
        preserveAspectRatio="none"
        className="h-full w-full opacity-[0.24]"
      >
        {TRACES.map((t) => (
          <motion.path
            key={t.d}
            d={t.d}
            fill="none"
            stroke={t.color}
            strokeWidth={t.width}
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
            initial={reduce ? false : { pathLength: 0, opacity: 0 }}
            animate={{ pathLength: 1, opacity: 1 }}
            transition={{ duration: reduce ? 0 : 1.7, delay: reduce ? 0 : t.delay, ease: "easeOut" }}
          />
        ))}
      </svg>
    </div>
  );
}
