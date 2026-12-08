import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";

const FORBIDDEN = [
  "mockServiceWorker",
  "setupWorker",
  "analysis_not_possible",
  "resting-ecg.edf",
  "flow-volume.csv",
];

async function* walk(dir) {
  let entries;
  try {
    entries = await readdir(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(full);
    else yield full;
  }
}

const offenders = [];
for await (const file of walk(".next")) {
  if (!/\.(js|mjs|json|html|rsc|map)$/.test(file)) continue;
  const text = await readFile(file, "utf8");
  for (const needle of FORBIDDEN) {
    if (text.includes(needle)) offenders.push(`${file}: ${needle}`);
  }
}

if (offenders.length) {
  console.error("Mock code leaked into the production build:\n" + offenders.join("\n"));
  process.exit(1);
}

console.log("Production bundle contains no mock service worker, handlers or fixtures.");
