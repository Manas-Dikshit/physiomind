import { copyFile, mkdir } from "node:fs/promises";

// The worker is a development asset. Keeping the canonical copy out of public/
// lets a production build prove it ships no mock service worker.
await mkdir("public", { recursive: true });
await copyFile("mocks/mockServiceWorker.js", "public/mockServiceWorker.js");
