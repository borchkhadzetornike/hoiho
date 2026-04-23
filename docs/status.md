# Project status

**Last updated:** 2026-04-23 (slices 0–5 complete; slice 6 next, then 7-8 sequentially)

## What's done

- **Slice 0 — bootstrap + config realignment. ✅**
- **Slice 1 — design foundation. ✅** Tokens, primitives (12), shell, gallery, self-hosted fonts. See journal.
- **Slice 2 — auth spine. ✅** Local auth + sha256-hashed sessions + audit-log rate limit + forced change. See journal.

- **Slice 4 — query history (audit_log projection). ✅**
  - `GET /queries?cluster_id=&limit=&offset=` projection over `audit_log` filtered to `query_*` event types. Returns `QueryRunOut` per row: id, at, actor_email, cluster_id+name, query_id, sql, sql_truncated, status (executed/rejected/failed), duration_ms / row_count / truncated / error / reason.
  - **Privacy default:** regular users see only their own queries (`actor_user_id = self`); superusers see all. Enforced server-side; the endpoint deliberately doesn't declare an `actor_user_id` query param so a smuggled `?actor_user_id=<other>` is silently ignored.
  - Alembic 0003 — composite `ix_audit_log_event_type_at` so the read stays on a small index range scan as audit_log grows.
  - **Rule of three** — extracted `audit_and_raise(session, *, ..., status_code, code, message) -> NoReturn`. Helper now owns the "audit + commit + raise HTTPException" sequence at all three legacy sites (LOGIN_FAILURE, QUERY_REJECTED, QUERY_FAILED) and every future audit-then-reject path.
  - Frontend: `/queries` page (Server Component initial fetch, Client `QueryHistoryList` paginates via URL search params). Re-run link navigates to `/clusters/[id]/query?sql=<encoded>` and the editor pre-fills via `initialSql` prop; user reviews then clicks Run.
  - 12 backend tests including the headline privacy invariants + pagination + cluster filter.

- **Slice 5 — read execution + parser. ✅**
  - `hoiho/clickhouse/parser.py` — sqlglot-based, ClickHouse dialect. Defence-in-depth: AST top-level allow-list (`Select`/`Describe`/`Union`/`Intersect`/`Except`) + descendant deny-list (Insert/Update/Delete/Create/Drop/Alter/TruncateTable/Detach/Grant/Revoke/Command) + regex on canonical SQL for SETTINGS/FORMAT/INTO OUTFILE/INTO DUMPFILE.
  - 94 parser tests including 19 hypothesis property tests. Invariant test asserts `validate_select` has zero explicit return statements — the structural single-acceptance-path guarantee.
  - **ADR-0008** — `SHOW`/`EXPLAIN` deferred. sqlglot CH dialect parses both as `Command` (its catch-all for unknown syntax), can't be allow-listed without also accepting SYSTEM/RENAME/ATTACH/OPTIMIZE. Filed [tobymao/sqlglot#7548](https://github.com/tobymao/sqlglot/issues/7548) upstream.
  - SETTINGS-and-FORMAT total rejection (stricter than ADR-0005 — sqlglot drops them silently from the AST in some positions; total rejection is the only safe rule). Documented in parser docstring + journal.
  - `hoiho/clickhouse/executor.py` — `execute_query()` validates → decrypts → opens async clickhouse-connect with `readonly=2` + `max_execution_time` + `query_id` setting → returns `QueryResult` (cols + rows + duration + truncated flag). Row cap 10 000.
  - `POST /clusters/{id}/query` — any user past must_change_password (writes are gated by parser + grants regardless of role). 12 route tests including audit-log invariants. Audit rows for query_executed / query_rejected / query_failed; query_id echoed for system.query_log join.
  - Frontend `/clusters/[id]/query` — Server Component fetches cluster, Client `QueryRunner` renders editor + result table with column types as the secondary line of each header. Cmd/Ctrl+Enter to run.
  - Sidebar updated; Query link added per cluster row.
  - E2E live: SELECT count(*) on demo.events returns 1000 in ~3ms; INSERT/multi-statement/SETTINGS readonly=0/SHOW TABLES all 400 with rule-naming messages.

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

## Next up — slice 6 (schema browser), then 7-8 sequentially

### Slice 6-8 substitutions for SHOW / EXPLAIN (ADR-0008)

The parser does not accept `SHOW` or `EXPLAIN` in v1, so any feature that would naturally reach for them must use the documented substitute. Slices 6-8 use the `system.*` tables for everything:

- **Slice 6 — schema browser** (`/clusters/[id]/databases`, `/clusters/[id]/databases/[db]/[table]`): never `SHOW DATABASES` / `SHOW TABLES` / `SHOW CREATE TABLE`. Use `SELECT name FROM system.databases`, `SELECT name FROM system.tables WHERE database = {db:String}`, `SELECT create_table_query FROM system.tables WHERE database = {db:String} AND name = {t:String}`. Column metadata via `system.columns`.
- **Slice 7 — fleet dashboard** (cross-cluster overview): per-cluster summaries via `system.parts` aggregates, `system.replicas`, `system.mutations` filtered for `is_done=0`. No SHOW.
- **Slice 8 — node detail**: `system.processes` for running queries, `system.query_log` (when enabled) for recent queries, `system.replication_queue` for replica state. No EXPLAIN ESTIMATE — cost gating happens post-hoc by reading `read_rows` / `read_bytes` from `system.query_log` keyed on the audited `query_id` (slice 5 writes that to the audit row).

If a slice 6-8 design draft proposes `SHOW` / `EXPLAIN`, it's a flag to fix the brief, not a flag to revisit ADR-0008.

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
- **ADR-0008** — `SHOW` and `EXPLAIN` deferred pending sqlglot CH dialect improvements. Tracks [tobymao/sqlglot#7548](https://github.com/tobymao/sqlglot/issues/7548). Refines ADR-0005.

## How to update this file

End of each slice: move items between sections, refresh the "Last updated" date, append a journal entry, write any new ADRs. Keep under one screen. See `skills/project-memory`.
