import { rm } from "node:fs/promises";

if (process.env.NEXT_PUBLIC_MOCK === "1") {
  console.error(
    "Refusing a production build with NEXT_PUBLIC_MOCK=1. Fixtures are for development and tests only.",
  );
  process.exit(1);
}

// `predev` recreates this from mocks/. A production build must not ship it.
await rm("public/mockServiceWorker.js", { force: true });
