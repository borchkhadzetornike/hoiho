# Project status

**Last updated:** 2026-04-22 (slice 0 complete; slices 1 and 2 ready to kick off in parallel)

## What's done

- **Slice 0 — bootstrap + config realignment. ✅**
  - 7 ADRs written: 0001 Postgres · 0002 local auth (NIST rationale) · 0003 Alembic · 0004 `@hey-api/openapi-ts` · 0005 `sqlglot` parser · 0006 self-hosted Material Symbols · 0007 Next 16 + Tailwind 4 (CSS-first).
  - `CLAUDE.md`, `docs/architecture.md`, and seven skills rewritten to match brief (python-backend, nextjs-frontend, devops-deploy, security-review, testing, api-contracts, clickhouse).
  - `.desings/` → `.design/` renamed; `.gitattributes` committed (LF for shell/text, CRLF for .bat, binary for images).
  - Backend scaffolded: FastAPI + SQLAlchemy 2.0 async via psycopg 3 + Alembic async + Pydantic v2 + slowapi + sqlglot + argon2-cffi + cryptography. `/healthz`, `/readyz`. Three tests pass (health + `allowed_origins` regression pins). `ruff check`, `ruff format --check`, `mypy --strict` green. `backend/uv.lock` committed.
  - Frontend scaffolded: Next 16.2.4 + React 19.2.4 + Tailwind 4.2.4 (CSS-first, `@theme inline`) + TypeScript strict (with `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes`) + pnpm 10.33.1 pinned via `packageManager` + Corepack. Vitest 4 + RTL + jest-dom + jsdom. `@hey-api/openapi-ts` configured. Placeholder `/`, `/api/health`, one vitest test. `pnpm type-check`, `pnpm lint`, `pnpm test`, `pnpm build` all green. `frontend/pnpm-lock.yaml` committed.
  - `docker-compose.yml` + two Dockerfiles spin up four healthy services from clean: `postgres:16-alpine`, `clickhouse/clickhouse-server:26.3`, `hoiho-backend`, `hoiho-frontend`. Image digests captured in the slice-0 journal entry.
  - ClickHouse seed: `hoiho_ro` (SELECT only), `hoiho_rw` (reserved for slice 5's grant-audit negative test), `demo.events` MergeTree with 1000 rows.
  - `.env.example` documented with key-generation instructions for `HOIHO_SECRET_KEY` and `HOIHO_DB_ENCRYPTION_KEY`. `.env` produced at test time; gitignored.

## In progress

_(nothing — slice 0 is closed)_

## Next up — slices 1 and 2 run in parallel

- **Slice 1 — design foundation.** Read `.design/` fully, write `docs/design-system.md`, populate `src/styles/tokens.css` with the full Kinetic-Precision token set, restructure `src/styles/globals.css` to use `@theme inline { --color-x: var(--x); … }` bindings, class-based dark mode (`@custom-variant dark` + `color-scheme: dark`), self-hosted Space Grotesk + Inter via `next/font/local` + self-hosted Material Symbols Outlined variable font, ~22 design-system primitives in `src/components/ui/`, `/design-system` gallery page. Specific follow-ups flagged in the slice-0 journal.
- **Slice 2 — auth spine.** First Alembic migration: `users` / `sessions` / `audit_log`. argon2 password hashing, session cookie middleware, `/auth/login` + `/auth/logout` + `/me` + `/me/change-password`, forced `must_change_password` flow (with the persistence regression test Tornike called out), login rate limit (slowapi), audit-log writes, initial-superuser seed. Frontend login page + session-cookie-aware layout + `useMe()`.
- Slices 3 → 9 sequential after 1 and 2 land green. Unchanged from phase-1 plan.

## Blocked

_(nothing)_

## Open questions / follow-ups

- **Refresh `skills/testing` re: Vitest 4 before slice 2 writes any real test** (flagged in the slice-0 journal entry — v4 introduced small config-shape changes).
- **`clickhouse-connect` async** — use `clickhouse_connect.get_async_client(...)` (official thread-pool wrapper; documented in `skills/clickhouse`). Watch for the 1.0.0 native-async migration; tracked in the slice-0 journal.
- **Host Node minimum is 22.12+** for Vitest 4 / rolldown. Dockerfile already uses `node:22-alpine`. Document in the slice-9 setup runbook; current local host is Node v25.9.0.
- **Subagent Bash is currently blocked by the harness**, so the `orchestrator → engineer → reviewer` loop ran from the main thread this slice. If your `.claude/settings.local.json` can allow subagent Bash, the full loop becomes usable from slice 1 onward.

## Decisions on record

- **ADR-0001** — Postgres 16 for hoiho's operational state.
- **ADR-0002** — Local password auth + opaque Postgres sessions for v1. Min length 12, no complexity rules (NIST SP 800-63B rationale).
- **ADR-0003** — Alembic async for schema migrations.
- **ADR-0004** — `@hey-api/openapi-ts` for TS client codegen; output to `frontend/src/lib/api/`.
- **ADR-0005** — `sqlglot` (ClickHouse dialect) for the SELECT-only parser. No regex.
- **ADR-0006** — Self-hosted Material Symbols Outlined; no Google Fonts CDN at runtime.
- **ADR-0007** — Next.js 16 + Tailwind 4 (CSS-first via `@theme`). Fallback path documented.

## How to update this file

End of each slice: move items between sections, refresh the "Last updated" date, append a journal entry, write any new ADRs. Keep under one screen. See `skills/project-memory`.
