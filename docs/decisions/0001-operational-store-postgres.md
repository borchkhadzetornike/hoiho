# ADR 0001: Postgres 16 for hoiho's operational store

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

hoiho needs an operational store for users, sessions, clusters (with encrypted credentials), and an audit log. The initial scaffolding assumed SQLite because v1 was expected to be a thin app with a "file on disk" persistence story. The phase-1 spec added:

- Multiple concurrent writes to `audit_log` (every login attempt + every cluster registration + every `must_change_password` flip).
- Foreign keys from `audit_log` and `sessions` into `users` — soft-delete semantics because we can't hard-delete users referenced by audit history.
- A serious testing story (testcontainers) for the same DB engine we ship.
- SQLAlchemy 2.0 async ORM models rather than hand-rolled SQL.

Those requirements make SQLite unpleasant:

- SQLite's single-writer lock serialises under the kind of bursty login-attempt concurrency we'll see even at 20 users.
- `aiosqlite` is usable but lags in features behind first-class async drivers.
- Soft-delete with FK-to-audit is possible in SQLite but adds ceremony the moment we want ON UPDATE CASCADE semantics.
- Running Alembic async against SQLite works but means CI runs a different engine than prod would use if we ever switched — always a bad smell.

## Decision

Use **Postgres 16** for all of hoiho's operational state. Stack:

- Driver: **psycopg 3** (`psycopg[binary,pool]`).
- ORM: **SQLAlchemy 2.0 async** (`sqlalchemy[asyncio]`).
- Migrations: **Alembic async** (ADR-0003).
- DSN: `postgresql+psycopg://` (same prefix for sync and async; SQLAlchemy selects behaviour based on the engine factory called).
- Local dev: Postgres 16 in `docker-compose.yml` alongside ClickHouse.
- Tests: `testcontainers-python` Postgres, session-scoped.

## Alternatives considered

- **SQLite (the original assumption).** Rejected for the reasons above: concurrent-write pain, weaker async story, different engines across envs if we ever add a second, audit-log FK ergonomics.
- **"Defer the choice; keep it abstract."** Rejected. Premature abstraction over a DB engine that costs us nothing to commit to now is more work than just committing.
- **MySQL.** Rejected. Postgres has better JSON support for `audit_log.detail`, better index semantics for our access patterns, and is what the team already runs.

## Consequences

**Positive**

- Real concurrency. No single-writer lock.
- Proper FK constraints and `ON DELETE RESTRICT` / soft-delete semantics.
- First-class testcontainers support; tests exercise the same engine as prod.
- Same URL prefix for sync/async via psycopg 3 — the engineer doesn't juggle two drivers.

**Negative**

- One more container at deploy time (Postgres 16-alpine — small, but real).
- Operational complexity moves from "file on disk" to "daemon": backup is now `pg_dump` / `pg_restore`; rollbacks depend on having a recent dump.
- `psycopg[binary]` depends on libpq being available at runtime — handled by the `python:3.12-slim` base image's own libs in the Dockerfile.

**Follow-ups**

- `docker-compose.yml` ships Postgres 16 (slice 0).
- Migrations via Alembic async — ADR-0003.
- Backup story: out of scope for v1; document `pg_dump` as the stopgap in the README.

## Notes

The `postgresql+psycopg://` URL prefix is confirmed by the SQLAlchemy 2.0 PostgreSQL dialect documentation; the same prefix works for `create_engine` (sync) and `create_async_engine` (async) — SQLAlchemy picks based on which factory is called, not the URL.
