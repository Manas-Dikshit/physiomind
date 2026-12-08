import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const ROOTS = ["app", "components", "lib"];
const CODE = /\.(ts|tsx)$/;

/** The schema is where the denylist is defined, so it is the one exemption. */
const ALLOW = new Set([join("lib", "schema", "result.ts")]);

function* walk(dir: string): Generator<string> {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) yield* walk(full);
    else yield full;
  }
}

function sourceFiles(): string[] {
  const files: string[] = [];
  for (const root of ROOTS) {
    for (const file of walk(join(process.cwd(), root))) {
      const relative = file.slice(process.cwd().length + 1);
      if (CODE.test(file) && !ALLOW.has(relative)) files.push(file);
    }
  }
  return files;
}

describe("interface copy", () => {
  it("uses no clinical vocabulary anywhere in the UI", () => {
    const banned =
      /\b(diagnos\w*|infarct\w*|epilep\w*|fibrillation|tachycardi\w*|bradycardi\w*|asthma\w*|copd|prescri\w*|medicat\w*|treatment|therapy)\b/i;
    const offenders = sourceFiles().flatMap((file) =>
      readFileSync(file, "utf8")
        .split(/\r?\n/)
        .map((line, i) => ({ file, line, i }))
        .filter(({ line }) => banned.test(line))
        .map(({ file, line, i }) => `${file.slice(process.cwd().length + 1)}:${i + 1}: ${line.trim()}`),
    );
    expect(offenders).toEqual([]);
  });

  it("never touches browser storage for signal data", () => {
    const storage = /\b(localStorage|sessionStorage|indexedDB)\s*[.[]/;
    const offenders = sourceFiles().filter((file) => storage.test(readFileSync(file, "utf8")));
    expect(offenders.map((f) => f.slice(process.cwd().length + 1))).toEqual([]);
  });
});
