# PhysioMind frontend

Next.js app for the PhysioMind evidence viewer. It formats, sorts and filters values
the backend computes; it never smooths, interpolates, fills or ranks anything itself.

## Run

```bash
pnpm install
pnpm dev          # http://localhost:3000, fixtures served by MSW
pnpm test         # schema invariants, formatting, stage reducer, copy lint
pnpm typecheck
pnpm lint
pnpm build
```

## Data sources

The backend has no HTTP layer yet, so the app builds against **generated fixtures**:

```bash
cd ../backend
python scripts/export_fixtures.py   # rewrites frontend/fixtures/
```

Every probe and result there comes from running the real `probe_file` / `analyze_file`
on synthetic files, never hand-written. `fixtures/manifest.json` indexes them and drives
both the mock server and the demo upload buttons.

- **Fixture mode** (default in development): MSW serves `fixtures/` through the worker in
  `public/mockServiceWorker.js`; a "Demo data" indicator is shown.
- **Real service**: set `API_INTERNAL_URL` (full URL including `/api/v1`) and the Next
  rewrite proxies it. Per the spec, signal data is never written to browser storage or
  sent to third parties.
- `NEXT_PUBLIC_MOCK=1` forces fixtures in a production build.

See `.env.example` for all variables.

## Not connected in this build

Because the backend has no FastAPI/OpenAPI/SSE layer, these are typed TODOs with designed
"not available" states, not invented output:

- live analysis stage events (the mock streams fixture-timed stages)
- signal plots
- the AI report and PDF export (`/report/[id]` is a placeholder page)

When those endpoints exist, replace the mock handlers in `mocks/handlers.ts` and drop the
corresponding TODO in `lib/api/`.

## Layout

```
app/          routes: /, /[domain], /analysis/[id], /report/[id], /methods, /privacy, /about
components/   UI by area: upload, analysis, results, evidence, ui, fx
lib/          api client/query hooks, Zod schema, formatting, SSE reducer, store, tokens helpers
fixtures/     backend-generated probes, results and manifest
mocks/        MSW handlers and fixture selection
styles/       design tokens (4px grid, evidence marks, dark/light)
tests/        Vitest suites, including the clinical-copy and storage lints
```

The schema in `lib/schema/result.ts` mirrors `backend/physiomind/core/schema.py` and
enforces the evidence invariants; keep the two in sync when the backend models change.
