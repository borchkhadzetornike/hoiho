# ADR 0004: `@hey-api/openapi-ts` for TypeScript API client generation

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

The backend is the source of truth for API shape (FastAPI + Pydantic v2 → `/openapi.json`). The frontend consumes a generated client. Three realistic options were on the table:

1. **`openapi-typescript`** — generates TypeScript *types* only. Fetchers are hand-written against those types.
2. **`openapi-typescript-codegen`** — historically the default for "codegen with typed methods", but the upstream repo has effectively stopped releasing; recent commits are sparse and issues sit.
3. **`@hey-api/openapi-ts`** — the community-maintained fork/successor of `openapi-typescript-codegen`. Active development, fetch-based client by default, configurable, well-typed.

## Decision

Use `@hey-api/openapi-ts`. Configuration:

- `frontend/openapi-ts.config.ts` with `input: "http://localhost:8000/openapi.json"`, `output: "src/lib/api"`.
- Dev dependency, pinned exact (`pnpm add -D -E @hey-api/openapi-ts`) — breaking changes in hey-api releases can cause noisy regen diffs; we upgrade deliberately.
- Default client: fetch (no axios).
- Script: `"generate-api": "openapi-ts"` in `frontend/package.json`.
- `frontend/src/lib/api/` **is** committed; CI regenerates and fails if the directory drifts from what the current OpenAPI spec would produce.
- Used by both Server Components (`await someEndpoint(...)`) and Client Components (wrapped in TanStack Query).

## Alternatives considered

- **`openapi-typescript`.** Rejected — types only means we hand-write fetch wrappers per endpoint. At ~20 endpoints this is real duplicated work; at ~50 it's a maintenance drag.
- **`openapi-typescript-codegen`.** Rejected — effective maintenance status is unclear; the community has migrated to hey-api. Picking the unmaintained ancestor is a future-us problem.
- **Custom codegen.** Rejected — we'd own a build tool we don't want to own.

## Consequences

**Positive**

- One typed method per operation; input params as typed objects; discriminated response types. Frontend callers don't construct URLs.
- Fetch-based — no extra runtime dep (we were going to use fetch anyway).
- Actively maintained upstream; bug fixes happen.
- Checked-in output means the generated client is greppable and reviewable.

**Negative**

- Pre-1.x / early maintenance status means breaking changes between minor releases are possible. Mitigation: pin exact version; upgrade deliberately in a dedicated PR with a regen diff review.
- Regen requires the backend be running at the configured URL — dev friction for anyone who changes a Pydantic model before starting the backend. Mitigation: `pnpm run generate-api` is one command; start backend via compose.

**Follow-ups**

- `skills/api-contracts` rewritten to reference the new tool and config shape.
- CI step added in slice 0 (or slice 2, once we have real endpoints to generate from): run `pnpm run generate-api`, fail on unexpected diff.
- When the first contract change lands (slice 2), verify the regen round-trip end-to-end and document any surprises in the journal.
