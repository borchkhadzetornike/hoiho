---
name: clickhouse
description: Use whenever writing or reviewing code that talks to ClickHouse — query construction, the SELECT-only parser, `system.*` tables, schema inspection, parameterized queries via `clickhouse-connect`, `FORMAT JSON`, `EXPLAIN ESTIMATE`, cost gating. Also covers the cluster-registration model and where read-only enforcement lives. Load for any task that touches the query path.
---

# ClickHouse conventions

This is the single most safety-critical surface in hoiho. Read all of it.

## The two-layer safety rule

> Every query MUST pass through the SELECT-only parser AND run as a ClickHouse user with no write grants.

If you're writing code that touches ClickHouse and you aren't sure both layers apply, stop. Re-read `CLAUDE.md` and `skills/security-review`.

- **Layer 1 — parser** (`hoiho.clickhouse.parser`): accepts `SELECT`, `DESCRIBE` / `DESC`, `SHOW`, `EXPLAIN`. Rejects everything else. Rejects multi-statement input. Rejects `INTO OUTFILE` / `INTO DUMPFILE`. Rejects comments that could hide statements in edge-case parsers. Rejects `SETTINGS` clauses that expand capability (e.g. `readonly=0`).
- **Layer 2 — grants**: hoiho connects to each cluster as a user with `GRANT SELECT ON *.* TO hoiho_ro` and nothing else. Operators provision this user when they register a cluster.

## Driver: `clickhouse-connect`

Official HTTP driver. One client per cluster, pooled.

```python
import clickhouse_connect

client = clickhouse_connect.get_client(
    host=cfg.host,
    port=cfg.port,
    username=cfg.ro_username,
    password=cfg.ro_password,
    secure=cfg.tls,
    settings={"readonly": 2, "max_execution_time": 30},
)
```

- `readonly=2` is a belt on top of belt-and-suspenders — forbids even settings changes that could enable writes.
- Always set `max_execution_time`. Never ship a query with unbounded runtime.

### Async usage

v1 hoiho uses `clickhouse_connect.get_async_client(...)` — same signature as `get_client`, returns an awaitable client. It's a thread-pool wrapper around the sync driver (provisional API), but it's the official async entry point. **Do not** write a custom `asyncio.to_thread()` wrapper.

```python
client = await clickhouse_connect.get_async_client(
    host=cfg.host,
    port=cfg.port,
    username=cfg.ro_username,
    password=cfg.ro_password,
    secure=cfg.tls,
    settings={"readonly": 2, "max_execution_time": 30},
)
await client.query("SELECT 1")   # same methods as sync, awaitable
```

Upstream README says `pip install clickhouse-connect[async]`, but 0.15.1's PyPI metadata does **not** publish an `async` extra. Install plain `clickhouse-connect` — the async wrapper is already in the base package. Journal entry 2026-04-22 documents this upstream rough edge.

**Migration flag (1.0.0):** the sync-wrapped `get_async_client()` is provisional. clickhouse-connect 1.0.0 will ship a native async constructor and retire this pattern. When 1.0 lands, expect a one-file rewrite at the client factory (`backend/src/hoiho/clickhouse/client.py`). Not a today problem — on the radar.

## Parameterized queries — always

Never string-format user input into SQL. Use `clickhouse-connect`'s parameter binding:

```python
result = client.query(
    "SELECT name, engine FROM system.tables WHERE database = {db:String}",
    parameters={"db": database_name},
)
```

Identifiers (database / table / column names) can't be parameterised the same way — they need strict validation against a known-safe regex **and** existence checks via `system.*` queries before interpolation. See `references/system-tables.md`.

## `system.*` is the source of truth

For anything "tell me about the cluster", go to `system.*` tables. Don't re-implement schemas or crawl.

Quick index:

| Question                              | Table                                          |
| ------------------------------------- | ---------------------------------------------- |
| What databases exist?                 | `system.databases`                             |
| What tables are in a database?        | `system.tables`                                |
| What columns does a table have?       | `system.columns`                               |
| How big is a table?                   | `system.parts` (aggregate where `active=1`)    |
| Replication health                    | `system.replicas`, `system.replication_queue`  |
| Active mutations                      | `system.mutations` (filter `is_done=0`)        |
| Currently running queries             | `system.processes`                             |
| Query history                         | `system.query_log` (if enabled — check first)  |
| Cluster topology                      | `system.clusters`                              |

Full cheat sheet with common queries: [references/system-tables.md](references/system-tables.md).

## Output format

- For programmatic reads: use the driver's `query` / `query_rows_stream` / `query_df`. Don't parse raw TSV unless you have a reason.
- For cost estimation before running a big query: `EXPLAIN ESTIMATE SELECT ...` returns rows-to-read and bytes-to-read. Useful to gate long-running queries.

## Parser layer: what it rejects

The parser is the application-level gate. It must reject:

- Any statement whose top-level keyword isn't one of: `SELECT`, `WITH ... SELECT`, `DESCRIBE` / `DESC`, `SHOW`, `EXPLAIN`.
- Multi-statement input (two or more statements separated by `;`).
- `INTO OUTFILE`, `INTO DUMPFILE`.
- `SYSTEM ...` commands (even read-ish ones — out of scope for v1).
- `SETTINGS` clauses that could re-enable writes (e.g. `SETTINGS readonly=0`).
- Queries that reference `INSERT`, `ALTER`, `CREATE`, `DROP`, `TRUNCATE`, `RENAME`, `ATTACH`, `DETACH`, `OPTIMIZE`, `KILL`, `GRANT`, `REVOKE` as the leading or a chained statement.

Prefer a real SQL parser (e.g. `sqlparse` as a first pass) plus hoiho-specific rules over regex. Regex will fail on edge cases.

## Cluster registration model

- A cluster config has: `id`, `label`, `host`, `port`, `tls`, `ro_username`, `ro_password` (encrypted at rest in Postgres), `env` tag.
- API routes accept `cluster_id` explicitly. **No "default cluster".** No session-scoped current cluster on the backend.
- A request that doesn't name a cluster is a 400.

## Things we do NOT do

- Build SQL with `f"...{user_input}..."`. Ever.
- Run `SYSTEM DROP ...` anything, even behind a flag. We don't manage clusters; we read them.
- Assume a `system.query_log` row exists — the cluster may not have it enabled.
- Hold a single shared client across clusters. One client per cluster.
- Cache schema for more than a short TTL — clusters change.
