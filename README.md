# hoiho

A read-only ClickHouse console for teams running multiple self-hosted clusters.

## Who it's for

5–20 internal engineers and analysts who need to browse schema, inspect rows, and run ad-hoc `SELECT`s across dev / staging / prod without the risk of an accidental `ALTER` or `DROP`.

## v1 scope

- Register and list multiple ClickHouse clusters.
- Browse databases, tables, columns, and schema.
- Run `SELECT`-only queries against any registered cluster.
- Show basic cluster state via `system.*` tables (replicas, mutations, parts).
- OIDC / SSO sign-in for hoiho itself.

## Non-goals

- No writes of any kind against ClickHouse.
- No multi-DB support (ClickHouse only).
- No alerting, scheduling, or saved dashboards.
- No RBAC management inside hoiho.
- No cross-cluster federated queries.

## Stack

- **Backend**: Python 3.12+, FastAPI, `uv`, ClickHouse via `clickhouse-connect`. App state in SQLite.
- **Frontend**: Next.js 15 (App Router), TypeScript, Tailwind, shadcn/ui, TanStack Query.
- **Deploy**: single Docker image.

## Quickstart

_(Backend and frontend are not yet scaffolded. When they are, this section will cover: clone, install deps, run backend + frontend, register a cluster, run a query.)_

## Docs

- `docs/architecture.md` — system sketch.
- `docs/status.md` — what's done, what's next.
- `docs/journal.md` — session log.
- `docs/decisions/` — ADRs.
- `CLAUDE.md` — conventions for Claude Code sessions.
