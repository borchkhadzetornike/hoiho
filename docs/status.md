# Project status

**Last updated:** 2026-04-23 (slices 0–3 complete; slice 4 / 5 next)

## What's done

- **Slice 0 — bootstrap + config realignment. ✅**
- **Slice 1 — design foundation. ✅** Tokens, primitives (12), shell, gallery, self-hosted fonts. See journal.
- **Slice 2 — auth spine. ✅** Local auth + sha256-hashed sessions + audit-log rate limit + forced change. See journal.

- **Slice 3 — cluster management. ✅**
  - `hoiho/crypto.py` — Fernet wrapper (process-wide cipher loaded from `HOIHO_DB_ENCRYPTION_KEY`, `init_cipher()` warmed in FastAPI lifespan, log-free, terse error messages). Six tests including invariant pins for "never logs plaintext or key" and "error messages don't echo key/token".
  - Alembic 0002 adds `clusters` (UUID PK, name unique, tier, ro_url, ro_user, `ro_password_ct BYTEA`, notes, is_active, created_by FK users RESTRICT, timestamps).
  - CRUD routes: `GET /clusters` (any authed user), `POST/PATCH/DELETE /clusters[/{id}]` (superuser). Soft-delete via `is_active=False`. PATCH rotates the credential when `ro_password` is supplied. Audit rows for CREATED / UPDATED / DELETED / TEST_CONNECTION.
  - `POST /clusters/{id}/test-connection` runs the three-check probe (TCP / auth / grants). Grants check parses `SHOW GRANTS` for any of 15 write verbs and rejects with the verb(s) named in the error message — second of CLAUDE.md's two-layer safety guarantee.
  - **Invariant test for password leakage** — `ClusterOut` Pydantic model literally cannot serialize the plaintext or ciphertext into its JSON form; field set is frozen against accidental future additions.
  - **Grant-audit verified live** — against compose ClickHouse: `hoiho_ro` passes all 3, `hoiho_rw` fails check 3 with `INSERT` named.
  - Frontend: `/clusters` (list, any user), `/clusters/new` and `/clusters/[id]/edit` (superuser, with `TestConnectionPanel` and `DeleteClusterButton`). `ClusterForm` uses react-hook-form + zod with separate create/edit schemas. Sidebar updated.
  - `docs/runbooks/crypto-key-rotation.md` — v1 explicitly does not implement rotation; pseudocode for offline rotation + the three operational steps the script wouldn't capture.

## In progress

_(nothing — slice 3 is closed)_

## Next up — slice 4 OR slice 5

Slice 4 (query history) and slice 5 (ClickHouse SELECT execution + sqlglot SELECT-only parser) can land in either order. Slice 5 ships the runtime half of the read-only guarantee that `clickhouse/probe.py` enforces at registration time, so 5 is the more defensible "ship next" if the choice is forced.

- **Slice 4 — query history surface.** New `query_runs` table; `POST /clusters/{id}/queries` writes a row before sending to CH; `GET /clusters/{id}/queries` lists recent runs (own user vs all for superuser). Frontend `/clusters/[id]/history` page. Per-row detail (text, runtime, rows returned, error if any).
- **Slice 5 — read execution + parser.** `hoiho/clickhouse/parser.py` using `sqlglot` (ClickHouse dialect): rejects anything that isn't a single SELECT (or `SELECT ... FORMAT`), no DDL/DML/SYSTEM. `POST /clusters/{id}/query` validates → connects via stored credential → returns rows JSON. Frontend `/clusters/[id]/query` page with editor (textarea for v1) + result table (CSV-style for v1, real DataTable lands in slice 6).

## Blocked

_(nothing)_

## Open questions / follow-ups

- **AppShell `currentPath` is hardcoded to `/`** in `(authed)/layout.tsx` because Server Component layouts don't natively know the request path. Sidebar active-state highlighting is therefore wrong for everything except `/`. Cosmetic, not functional. Options: middleware that sets an `x-pathname` header → `headers()` in the layout, or refactor Sidebar to a Client Component using `usePathname`. Slot for slice 6.
- **Replace hand-rolled `src/lib/api-client.ts` with `@hey-api/openapi-ts` output** — slice 3 added 6 new endpoints, codegen is now genuinely worth the swap.
- **Cluster page actions need a Modal primitive** — the soft-delete confirmation uses `window.confirm()`. Slot for the design system's deferred primitives list.
- **`clickhouse-connect` 1.0.0 is provisional async** — the slice-3 probe gets a `FutureWarning` from `get_async_client` recommending the prerelease native-async branch. Tracked in slice-0 journal; revisit when 1.0 ships.

## Decisions on record

- **ADR-0001** — Postgres 16 for hoiho's operational state.
- **ADR-0002** — Local password auth + opaque Postgres sessions for v1. Min length 12, no complexity rules. Amendment: `sessions.token_hash = sha256(raw_token)`.
- **ADR-0003** — Alembic async for schema migrations.
- **ADR-0004** — `@hey-api/openapi-ts` for TS client codegen; output to `frontend/src/lib/api/`.
- **ADR-0005** — `sqlglot` (ClickHouse dialect) for the SELECT-only parser. No regex.
- **ADR-0006** — Self-hosted Material Symbols Outlined + text fonts; no Google Fonts CDN at runtime.
- **ADR-0007** — Next.js 16 + Tailwind 4 (CSS-first via `@theme`). Fallback path documented.

## How to update this file

End of each slice: move items between sections, refresh the "Last updated" date, append a journal entry, write any new ADRs. Keep under one screen. See `skills/project-memory`.
