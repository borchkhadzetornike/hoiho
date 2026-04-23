# hoiho

A read-only ClickHouse console for teams running multiple self-hosted clusters (dev / staging / prod). Browse databases, inspect schemas, run `SELECT` queries, compare cluster state — nothing that writes.

## Who it's for

5–20 internal engineers and analysts who need a safe, shared UI on top of multiple self-hosted ClickHouse clusters. Read-only by construction — parser layer + ClickHouse-side grants both forbid writes.

## Stack

- **Backend** — Python 3.12, FastAPI, SQLAlchemy 2.0 async, psycopg 3, Alembic. State in Postgres 16 (ADR-0001).
- **Frontend** — Next.js 16 (App Router, `src/` layout), TypeScript strict, Tailwind 4 (CSS-first, design tokens), pnpm 10. Self-hosted fonts + Material Symbols. No shadcn/ui, no TanStack Query — we use Server Components + a generated TS client.
- **Auth** — local password, Argon2id hashes, HttpOnly Postgres-backed sessions. Min password length 12. No OIDC / SSO in v1 (ADR-0002).
- **Deploy** — `docker compose`: four services (backend, frontend, Postgres, ClickHouse).

## Quickstart

Requires: Docker + Docker Compose. That's it.

```bash
git clone <this-repo> hoiho
cd hoiho
cp .env.example .env        # generate real keys — see "Keys" below
docker compose up -d --wait
open http://localhost:3000  # or: xdg-open / start, depending on OS
```

First login uses the seed credentials from `.env`:

- email: `admin@example.com`
- password: whatever you set as `HOIHO_INITIAL_SUPERUSER_PASSWORD` (default `change-me-please-12plus`)

You'll be bounced to `/change-password` — forced on first login (ADR-0002). Pick a real password; this one is public.

### Keys

`./scripts/gen-keys.sh` uses `openssl rand` to generate both secrets and writes them into a fresh `.env`. Idempotent: it refuses to overwrite an existing `.env` — rotating `HOIHO_DB_ENCRYPTION_KEY` invalidates every stored cluster credential (see `docs/runbooks/crypto-key-rotation.md`).

If you'd rather set the keys by hand:

```bash
# HOIHO_SECRET_KEY — session cookie signing. 32+ urlsafe-base64 bytes.
openssl rand -base64 32 | tr '+/' '-_' | tr -d '=\n'

# HOIHO_DB_ENCRYPTION_KEY — Fernet key, 32 bytes urlsafe-base64 with padding.
openssl rand -base64 32 | tr '+/' '-_'
```

Paste into `.env` replacing the `replace-me-with-...` placeholders. The backend refuses to start with a missing or malformed Fernet key (`init_cipher()` in the FastAPI lifespan — ADR-0002 amendment).

## Walkthrough (every surface in one pass)

After logging in and changing the password:

1. **Register a cluster** — click **Add cluster** on `/clusters`. Fill in name, tier, read URL (e.g. `http://clickhouse:8123`), read user / password. The compose stack ships a `hoiho_ro` user with password `hoiho_ro_password` and a 1000-row `demo.events` table you can probe against.
2. **Test the connection** — on the cluster edit page, **Run probe**. Three checks: TCP reachable → auth → grants SELECT-only. If the user has `INSERT` or any write grant, check #3 fails with the verb named. This is hoiho's second safety layer (ADR-0005).
3. **Fleet** — `/fleet` shows every active cluster at a glance. Polls every 10s by default (configurable + persisted in localStorage). `healthy` / `degraded` / `down` per cluster, based on `system.replicas`, `system.replication_queue`, and `system.mutations`.
4. **Overview** — click **Overview** on a cluster. Four panels: nodes (`system.clusters`), replication, active queries (`system.processes`), resources (uptime / memory / load / disk).
5. **Node detail** — click a host row on Overview. Four panels: metrics, recent errors (`system.errors`), active merges, replication queue.
6. **Schema browser** — `Schema` link on the cluster card / list row. Databases → tables → columns + CREATE statement. `system.*` everywhere; no `SHOW` (ADR-0008 — sqlglot's CH dialect parses SHOW as `Command`, indistinguishable from `SYSTEM`/`RENAME`, so we deferred both).
7. **Query** — `Query` link. SELECT-only editor; parser rejects `INSERT` / `DROP` / `SETTINGS readonly=0` / `SHOW TABLES` with a rule-naming error. `Cmd/Ctrl+Enter` runs. From the table-detail page, the **Sample 10 rows** link pre-fills the editor via `?sql=...`.
8. **History** — `/queries` lists your recent queries (superusers see everyone's — see journal 2026-04-23 for privacy rationale). Click a row to expand the full SQL; **Re-run** navigates back to the query page with the editor pre-filled.
9. **Logout** — Sign out on `/me`.

## Demo reset

Any time you want a clean slate (first time through, or after experimenting):

```bash
./scripts/reset-demo.sh       # POSIX
# or:
./scripts/reset-demo.ps1       # Windows PowerShell
```

This is `docker compose down -v` + fresh `up -d --wait` + seed admin password change + one registered demo cluster + a few illustrative queries in history. Idempotent.

## Dev setup (optional — running outside Docker)

If you want hot-reload while editing:

**Backend:**

```bash
cd backend
uv sync --group dev
HOIHO_DATABASE_URL=... uv run alembic upgrade head
HOIHO_DATABASE_URL=... uv run uvicorn hoiho.main:app --reload --port 8000
```

`.env` keys still apply; export them into your shell or use `uv run --env-file ../.env ...`.

**Frontend:**

```bash
cd frontend
corepack enable pnpm         # Windows: use `npx -y pnpm@10.33.1 <cmd>` if Corepack can't write shims
pnpm install
pnpm run dev                 # serves http://localhost:3000
```

The frontend reads `NEXT_PUBLIC_API_URL` (defaults to `http://backend:8000` in Docker, `http://localhost:8000` in-browser) so the dev server points at a backend you run yourself.

## Tests

**Backend:**

```bash
cd backend
HOIHO_TEST_CH_URL=http://localhost:8123 uv run pytest
```

`HOIHO_TEST_CH_URL` enables ClickHouse integration tests (probe, executor, schema, fleet, node-detail against the live compose CH). Skipped if unset.

**Frontend unit:**

```bash
cd frontend
pnpm test
```

**Frontend E2E (Playwright):**

```bash
cd frontend
pnpm exec playwright test
```

The E2E test assumes the full compose stack is up and the admin seed password is the `.env` value. Run `./scripts/reset-demo.sh` first if state is surprising.

## Docs

- `docs/architecture.md` — system sketch.
- `docs/status.md` — what's done, what's next, v2 backlog.
- `docs/journal.md` — session log, append-only.
- `docs/decisions/` — ADRs.
- `docs/runbooks/` — operational runbooks (crypto key rotation, dev reset).
- `docs/design-system.md` — tokens + primitive inventory.
- `CLAUDE.md` — conventions for Claude Code sessions.

## Troubleshooting

**Backend won't start, "HOIHO_DB_ENCRYPTION_KEY is missing or not a valid Fernet key".**
The `.env` still has the placeholder. Generate one with the `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` command above and paste into `.env`. Same for `HOIHO_SECRET_KEY` if it complains there.

**`docker compose up` hangs on a container's health check.**
Usually the ClickHouse init SQL or Alembic migration on first boot. `docker compose logs backend` / `docker compose logs clickhouse` surfaces the actual error. `./scripts/reset-demo.sh` (or manually `docker compose down -v && up -d --wait`) recovers.

**Login fails with correct credentials.**
You may have hit the login rate limit (5 failures per 15 min per IP+email). Check `docker compose exec -T postgres psql -U hoiho -d hoiho -c "SELECT event_type, count(*) FROM audit_log WHERE event_type='login_failure' GROUP BY 1;"` — if the count is ≥5, either wait 15 min or `DELETE FROM audit_log WHERE event_type='login_failure';` as a dev shortcut.

**Windows: Corepack can't enable pnpm** (`EPERM: operation not permitted`).
Node installed under `C:\Program Files\` is admin-only for shim writes. Use `npx -y pnpm@10.33.1 <cmd>` instead — caches pnpm per-user via npm's exec.

**I ran a query and it shows `SETTINGS` / `SHOW TABLES` / `INSERT` as rejected.**
Working as designed — parser rejects anything that isn't a single `SELECT` / `DESCRIBE` (ADR-0005 + ADR-0008). Use `system.*` tables for schema introspection. See `docs/decisions/0008-show-explain-deferred.md`.

## Licence

TBD (internal). See `LICENCE` if present.
