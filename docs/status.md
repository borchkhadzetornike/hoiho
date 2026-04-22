# Project status

**Last updated:** 2026-04-22 (slices 0, 1, 2 complete; slice 3 — cluster management — next)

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

- **Slice 1 — design foundation. ✅**
  - Full Kinetic-Precision token palette in `src/styles/tokens.css` (five surface tiers, primary=#ffcc01, on-* pairs, outline, status tones); `@theme inline` bindings in `globals.css`.
  - Dark-mode: `@custom-variant dark (&:where(.dark, .dark *))` + `color-scheme: dark` on `:root` (native controls themed correctly).
  - Fonts self-hosted: Space Grotesk + Inter via `next/font/local`; Material Symbols via direct `@font-face`. No runtime CDN fetch. ADR-0006 now covers text fonts too.
  - `Icon` wrapper enforces the a11y contract (decorative → `aria-hidden`; labelled → `role="img"` + `aria-label`).
  - 12 primitives in `src/components/ui/` (Button, Input, Textarea, Label, FormField, Card, Badge, Chip, StatusDot, Avatar, Spinner, plus the gallery).
  - `src/components/shell/` (AppShell, Sidebar, NavItem, Topbar); "Coming soon" entries render as `<div>` + Soon `<Chip>`, not anchors.
  - `/design-system` gallery page documents every token + primitive.
  - `docs/design-system.md` captures hard rules, token reference, radius decision (Tailwind names, HTML-export values), deferred-primitives list.
  - Verification: `pnpm type-check`, `pnpm lint`, Vitest 12/12, `pnpm build` — all green.

- **Slice 2 — auth spine. ✅**
  - First Alembic migration: `users` / `sessions` / `audit_log` (all pg-specific UUID/BYTEA/JSONB types).
  - Session tokens: `secrets.token_urlsafe(32)` raw to the browser cookie, `sha256(token)` stored at rest in `sessions.token_hash BYTEA` (ADR-0002 amendment).
  - argon2-cffi password hashing (`hash_password` / `verify_password`), min 12 chars per ADR-0002.
  - `/auth/login`, `/auth/logout`, `/me`, `/me/change-password` — all with audit writes to `audit_log`.
  - Rate limit: audit-log counter over `LOGIN_FAILURE` where `ip = $1 AND detail->>'email' = $2 AND at > now() - interval '15 minutes'`. Per IP-+-email, not per IP alone. 5/15min. slowapi in deps but unused here.
  - Forced `must_change_password` flow; flag cleared only on successful change. Explicit `test_must_change_password_persists_across_crashed_session` regression test.
  - Initial-superuser seed in FastAPI lifespan.
  - Windows testcontainers: `WindowsSelectorEventLoopPolicy` + `TESTCONTAINERS_RYUK_DISABLED=true` set at the top of `conftest.py`.
  - Frontend pages: `/login` (public), `/me` (authed), `/change-password` (authed). `(authed)/layout.tsx` guard + `resolveUser()` cached via React `cache()`.
  - Client components: `LoginForm`, `ChangePasswordForm`, `LogoutButton`. react-hook-form + zod. Maps `ApiError.code` (`INVALID_CREDENTIALS`, `ACCOUNT_DISABLED`, `RATE_LIMITED`, `INVALID_CURRENT_PASSWORD`, `PASSWORD_UNCHANGED`) to human-readable messages.
  - Hand-rolled `src/lib/api-client.ts` covering login/logout/me/change-password; `ApiError` class; `credentials: "include"`. Will be replaced by `@hey-api/openapi-ts` codegen on first run.
  - Verification: backend pytest 18/18, ruff clean, mypy strict clean; frontend Vitest 16/16, `pnpm type-check`, `pnpm lint`, `pnpm build` — all green.

## In progress

_(nothing — slices 1 and 2 are closed)_

## Next up — slice 3 (cluster management)

- **Backend.** Add `clusters` table (name, tier, read-only ClickHouse URL, Fernet-encrypted credential blob, created_by, is_active, timestamps). CRUD endpoints under `/clusters` — superuser-only for write, any authed user for read. `test-connection` probe that issues `SHOW GRANTS` against the candidate credential and records the result in the audit log (grant-audit). Fernet key sourced from `HOIHO_DB_ENCRYPTION_KEY`.
- **Frontend.** `/clusters` list, `/clusters/new`, `/clusters/[id]/edit`. Superuser badge on topbar or nav to gate the write surfaces on the client too (server enforces; the client hint is UX only). `(authed)` layout already in place from slice 2.
- Slice 4 (query history + slow-query surfaces) and 5 (ClickHouse read + grant-audit end-to-end) follow in order.

## Blocked

_(nothing)_

## Open questions / follow-ups

- **Replace the hand-rolled `src/lib/api-client.ts` with `@hey-api/openapi-ts` output** (ADR-0004). Run `pnpm run generate-api` against the live backend and commit the generated `src/lib/api/` — call-site shapes are already aligned so the swap is mechanical. Keep for slice 3 (several new endpoints land there, so codegen is about to pay off).
- **`@hey-api/openapi-ts` needs a live backend OpenAPI.** Confirm `/openapi.json` exposes `/auth/*` and `/me/*` routes after the slice-2 image rebuild (`docker compose build backend && docker compose up -d --wait backend`).
- **`clickhouse-connect` async** — use `clickhouse_connect.get_async_client(...)` (official thread-pool wrapper; documented in `skills/clickhouse`). Watch for the 1.0.0 native-async migration; tracked in the slice-0 journal.
- **Host Node minimum is 22.12+** for Vitest 4 / rolldown. Dockerfile already uses `node:22-alpine`. Document in the slice-9 setup runbook; current local host is Node v25.9.0.
- **Subagent Bash is currently blocked by the harness**, so the `orchestrator → engineer → reviewer` loop ran from the main thread this slice. If `.claude/settings.local.json` can allow subagent Bash, the full loop becomes usable from slice 3 onward.

## Decisions on record

- **ADR-0001** — Postgres 16 for hoiho's operational state.
- **ADR-0002** — Local password auth + opaque Postgres sessions for v1. Min length 12, no complexity rules (NIST SP 800-63B rationale). Amendment: `sessions.token_hash` stores `sha256(raw_token)`, not the raw token.
- **ADR-0003** — Alembic async for schema migrations.
- **ADR-0004** — `@hey-api/openapi-ts` for TS client codegen; output to `frontend/src/lib/api/`.
- **ADR-0005** — `sqlglot` (ClickHouse dialect) for the SELECT-only parser. No regex.
- **ADR-0006** — Self-hosted Material Symbols Outlined + text fonts; no Google Fonts CDN at runtime.
- **ADR-0007** — Next.js 16 + Tailwind 4 (CSS-first via `@theme`). Fallback path documented.

## How to update this file

End of each slice: move items between sections, refresh the "Last updated" date, append a journal entry, write any new ADRs. Keep under one screen. See `skills/project-memory`.
