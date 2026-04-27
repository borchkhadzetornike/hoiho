# Project status

**Last updated:** 2026-04-24 (slices 0–9 complete + polish-1 shipped + fleet improvement pass shipped)

## What's done

- **Slice 0 — bootstrap + config realignment. ✅**
- **Slice 1 — design foundation. ✅** Tokens, primitives (12), shell, gallery, self-hosted fonts. See journal.
- **Slice 2 — auth spine. ✅** Local auth + sha256-hashed sessions + audit-log rate limit + forced change. See journal.

- **Fleet improvement pass — 2026-04-24. ✅** Three commits:
  - `feat(fleet): density + visual hierarchy + env grouping + refresh interval fix` (Group 1) — 2×2 metrics, card-tint-by-status, prod/staging/dev sections with auto-skip-when-single, refresh default reconfirmed at 10s.
  - `feat(fleet): fleet-wide rollups + per-card thresholds` (Group 2) — 4-tile rollup strip (active queries / nodes / data under mgmt / stuck mutations), threshold-tone coloring on per-card metric values via `src/lib/fleet-thresholds.ts`, meta-query filter extended to `system.parts`.
  - `feat(fleet): status transition tracking + sparklines (migrations 0004, 0005)` (Group 3) — `cluster_status_snapshots` rolling state with two-probe flap mitigation, `cluster_probe_history` rolling 30-row buffer per cluster with aggregator-owned cleanup, `cluster_status_changed` audit events, "Recent changes" section on `/fleet`, inline SVG sparklines (no library) for probe latency + retries, soft-delete cascade on snapshot + history (Tornike's add).
  - Journal entries per group. See `docs/journal.md` 2026-04-24.

- **Slice 9 — final polish. ✅**
  - ADR-0004 honoured: `pnpm run generate-api` now actually runs. `frontend/src/lib/api/` holds the generated SDK + types + client runtime. `frontend/src/lib/api-client.ts` rewritten as a thin wrapper delegating to the generated SDK; historic function names + `ApiError` class preserved so call sites didn't move. `scripts/patch-generated.mjs` prepends `// @ts-nocheck` to the generated runtime.
  - Playwright 1.59 installed; `frontend/e2e/golden-path.spec.ts` covers every shipped surface in one test: login (seed) → forced change → register cluster → fleet healthy → overview 4 panels → node detail 4 panels → schema L1/L2/L3 → SELECT count(*) returns 1000 → INSERT rejected with `READ_ONLY_VIOLATION` → history shows both → logout → `/me` bounces to `/login`. 3.6s on the compose stack.
  - `scripts/gen-keys.sh` (openssl-based, universal) + `scripts/reset-demo.sh` (down -v + seed admin + register demo-ro cluster + run a few queries).
  - README rewritten top-to-bottom. Verified via clean-clone into `/c/temp/hoiho-clean`: one friction point found (scripts/ not yet committed), fixed, re-verified green. Ephemeral friction log at `docs/clean-clone-log.md`.
  - Journal names the **silent cross-cutting debt** pattern (hey-api never run, Playwright never installed, README frozen) — flagged for v2 planning.

- **Slice 8 — L2 cluster overview + L3 node detail. ✅**
  - **Scope broadened** mid-session: slice 7 shipped fleet-only, so L2 (owed from the original slice-7 brief) moved into slice 8 alongside L3. Journaled.
  - `GET /clusters/{id}/overview` — four panels concurrent under asyncio.gather: nodes (`system.clusters`), replication (`system.replicas` + `system.replication_queue` + `system.mutations`), processes (`system.processes` with hoiho meta-queries filtered out), resources (`system.asynchronous_metrics` + `system.metrics.Query`). Per-panel error fields; endpoint always 200.
  - `GET /clusters/{id}/nodes/{host}` — four panels: merges (`system.merges`), replication_queue, recent_errors (`system.errors` top 10), metrics. Hostname regex + membership check against `system.clusters`. `is_local_replica` flag wired for v2 multi-replica routing (surfaced to UI as a badge today).
  - Frontend `/clusters/[id]/overview` + `/clusters/[id]/nodes/[host]` — Server Components, `dynamic = "force-dynamic"`. Breadcrumbs at each level. New `<PanelError />` helper (8-call-site usage for per-panel error cards). Five hoiho-data-tables total across the two pages.
  - Fleet cards now link to Overview as the primary drill-down; cluster list row adds Overview alongside Schema / Query / Edit.
  - 15 backend tests including live-CH integration for both levels, hostname regex rejections, unknown-host 404, unreachable-cluster 502.

- **Slice 7 — fleet dashboard. ✅**
  - `GET /fleet` — concurrent per-cluster probes via `asyncio.gather(..., return_exceptions=True)` with outer `asyncio.wait_for(HOIHO_FLEET_CLUSTER_TIMEOUT_SECS + 0.5s slack)`. One dead cluster never blocks the others; exceptions become `down` with a scrubbed error message. Endpoint always returns 200.
  - Status taxonomy (pinned in journal 2026-04-23 before implementation): **healthy** (probe ok + all signals clean), **degraded** (probe ok + ≥1 signal off), **down** (probe failed). Signals: `system.replicas` is_readonly count, `system.replication_queue` max num_tries (≥10 trips), `system.mutations` stuck count (is_done=0 AND create_time older than 15 min).
  - **Stale is UI-overlay only** — never server-reported. Client computes `time-since-last-success > 3 × refresh_secs` → banner.
  - Frontend: Server Component initial fetch (`dynamic = "force-dynamic"`), Client `FleetDashboard` polls `/fleet` every N seconds (localStorage `hoiho:fleet:refresh_secs`, default 10, options 5/10/30/60/300). Pauses on `document.hidden`, resumes with catch-up poll on visibility. Summary tile (X/Y healthy) + per-cluster cards with StatusDot + metrics + down/degraded detail.
  - Sidebar: `/fleet` is the top shipped entry (icon `dashboard`) — landing view for operators.
  - 8 backend tests including the headline **one dead cluster does not block** concurrency pin (live CH + `host.invalid` → 200 under 8s total, real cluster healthy + bogus down with scrubbed DNS error).

- **Slice 6 — schema browser. ✅**
  - Three endpoints, all reading `system.*` exclusively (ADR-0008 compliant — zero SHOW, zero EXPLAIN):
    - `GET /clusters/{id}/databases` (system.databases, INFORMATION_SCHEMA filtered)
    - `GET /clusters/{id}/databases/{db}/tables` (system.tables)
    - `GET /clusters/{id}/databases/{db}/tables/{table}` (system.tables + system.columns + create_table_query)
  - Every `db` / `table` URL component validated through `validate_identifier()` before touching ClickHouse; parameter-bound for value slots. 16 backend tests including live-CH integration.
  - Factored `open_readonly_client(cluster, timeout_secs)` + `safe_close(client)` helpers out of `executor.py`; schema endpoints share them with `execute_query`. Single owner of the `readonly=2 + max_execution_time` client setup.
  - Frontend: three levels with breadcrumbs — `/clusters/[id]/schema` (databases), `/clusters/[id]/schema/[db]` (tables), `/clusters/[id]/schema/[db]/[table]` (columns + CREATE + Sample 10 rows link).
  - **Primitive-gap answer — `.hoiho-data-table` CSS class**, not a DataTable component. Every tabular surface uses `<table className="hoiho-data-table">` + the wrapping `overflow-x-auto` div. QueryRunner's ResultTable retrofitted in the same commit so no drift. When slices 7-8 reveal the real shared behavior (row-click, sortable, etc.) the class stays; a component becomes additive.
  - Cluster list row gets a Schema link alongside Query / Edit.
  - Three abstraction patterns named in the journal: **extract-after-three-uses** (audit_and_raise), **defer-until-shape-reveals-itself** (DataTable), **extract-style-only-first** (hoiho-data-table class). Not a skill yet — wait for two uses each before pattern-ifying.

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

## v1 ships + polish-1

All nine planned slices are green. Playwright golden-path E2E passes from a clean-clone compose bring-up. The README quickstart has been verified literally from `/tmp`. A scoped **polish-1** pass ran on top of v1: Add-cluster button wrapping fixed, page-header pattern extracted to `<PageHeader>`, sidebar decluttered (Profile / Settings / Help / Docs removed; Users / Dictionary / Metrics stay as SOON), top-bar wordmark duplication removed, bell + gear removed, avatar becomes a real dropdown menu (email + Profile / Change password / Sign out), AppShell `currentPath` wiring fixed by converting Sidebar to a Client Component using `usePathname()`. See journal entry 2026-04-23 "polish-1 complete".

## v2 backlog

One-line what + one-line why-deferred per item — enough context that a future session can pick any of them up without re-deriving the reasoning.

- **Modal primitive for destructive actions** — `window.confirm()` is used for cluster soft-delete. Deferred because nobody has complained and the design system's Modal primitive hasn't been designed.
- **`clickhouse-connect` 1.0.0 native async migration** — the current `get_async_client()` is a thread-pool wrapper flagged `FutureWarning`. Deferred because upstream 1.0 hasn't released yet.
- **SQL-in-URL truncation fallback** — re-run via `?sql=` may silently truncate for queries above ~1500 chars on older browsers. Deferred: no concrete reproduction; switch to server-side session state if it surfaces.
- **`_safe_close` duplication** — `hoiho/clickhouse/probe.py` carries a copy alongside the extracted one in `executor.py`. Deferred: one extra function, fold in when a third call site needs the same thing (rule-of-three).
- **Breadcrumbs extraction** — 4 call sites now (schema L1/L2/L3 + node detail). Deferred: 15-line inlined `<nav>`s aren't painful and the abstraction isn't settled (segment count varies 2-5).
- **Tier-tone helper** — 2 call sites (cluster list, fleet cards). Deferred: rule-of-three not hit after slice-8 recount.
- **`hoiho-data-table` as a component** — 7 class usages across slices 5-8. Deferred until a sort/row-click need reveals the real shared behaviour; the CSS class stays regardless.
- **hey-api runtime `exactOptionalPropertyTypes` compatibility** — `core/*.gen.ts` needs `// @ts-nocheck` via `scripts/patch-generated.mjs`. Deferred: pinned upstream; drop the pragma when the runtime is strict-clean.
- **`skills/project-memory`: brief-vs-shipped enumeration at checkpoint** — lesson from slice 7/8 scope miss. Deferred per Tornike's slice-9 triage: add after slice 9.
- **Maintenance-slice pattern** — an explicit owner-slice for cross-cutting concerns (CI, codegen, docs, test tooling) so they don't accumulate as silent debt. Deferred: flagged in slice-9 journal as the v2 planning takeaway. Not a code change.
- **Extract `recent_changes` from `/fleet` into a generic `/audit` endpoint** — currently inlined on the `/fleet` response because `/fleet` is the only consumer of `cluster_status_changed` audit events. **Trigger condition (explicit, per Tornike's fleet-pass sign-off):** when a second consumer for `audit_log` queries appears (admin audit viewer, transition history page, etc.). Until then the inline form keeps the polling-cadence symmetry between writer and reader.
- **Aggregator-owned `cluster_probe_history` cleanup is in the `/fleet` hot path** — works at small scale (per-request DELETE touches only active-cluster tails). Watch the journal if a 50+-cluster / 10s-poll fleet ever surfaces a hotspot. Easy to forget that table cleanup now runs on every aggregator invocation.
- **Cut a `v1.1.0` tag** — slice 9 polish + polish-1 + the fleet improvement pass have all landed post-`v1.0.0`. Per Tornike's instinct: tag after one more pass (probably the navigation polish) so there's a stable "what real users got" reference. Decide the cut point at the next pass close-out.

### Slice 6-8 substitutions for SHOW / EXPLAIN (ADR-0008)

The parser does not accept `SHOW` or `EXPLAIN` in v1, so any feature that would naturally reach for them must use the documented substitute. Slices 6-8 use the `system.*` tables for everything:

- **Slice 6 — schema browser** (`/clusters/[id]/databases`, `/clusters/[id]/databases/[db]/[table]`): never `SHOW DATABASES` / `SHOW TABLES` / `SHOW CREATE TABLE`. Use `SELECT name FROM system.databases`, `SELECT name FROM system.tables WHERE database = {db:String}`, `SELECT create_table_query FROM system.tables WHERE database = {db:String} AND name = {t:String}`. Column metadata via `system.columns`.
- **Slice 7 — fleet dashboard** (cross-cluster overview): per-cluster summaries via `system.parts` aggregates, `system.replicas`, `system.mutations` filtered for `is_done=0`. No SHOW.
- **Slice 8 — node detail**: `system.processes` for running queries, `system.query_log` (when enabled) for recent queries, `system.replication_queue` for replica state. No EXPLAIN ESTIMATE — cost gating happens post-hoc by reading `read_rows` / `read_bytes` from `system.query_log` keyed on the audited `query_id` (slice 5 writes that to the audit row).

If a slice 6-8 design draft proposes `SHOW` / `EXPLAIN`, it's a flag to fix the brief, not a flag to revisit ADR-0008.

## Blocked

_(nothing)_

## Open questions / follow-ups

_(none — all rolled into **v2 backlog** above.)_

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
