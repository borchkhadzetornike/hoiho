# hoiho

A read-only ClickHouse console for teams running multiple self-hosted clusters (dev / staging / prod). Browse databases, inspect schemas, run `SELECT` queries, compare cluster state — nothing that writes.

## Non-goals (v1)

Say no to these without discussion:

- **No writes to ClickHouse.** No `INSERT`, `ALTER`, `CREATE`, `DROP`, `UPDATE`, `DELETE`, `TRUNCATE`, `RENAME`, `ATTACH`, `DETACH`, `OPTIMIZE`, `KILL`, `GRANT`, `REVOKE`, `SYSTEM` — nothing that mutates a cluster.
- **ClickHouse only.** No Postgres, no MySQL, no BigQuery as targets. (Postgres *is* hoiho's own operational store — see ADR-0001.)
- **Multi-cluster first-class.** The backend always knows which cluster a request targets. No "default cluster" shortcuts.
- **No RBAC management in hoiho.** We read ClickHouse users/grants, we don't create or modify them. Permission changes happen on the cluster.
- **No alerting, no scheduling, no saved dashboards.** Users run queries; they copy results elsewhere.
- **No cross-cluster JOINs or federated queries.**
- **No OIDC / SSO in v1.** Local password auth only. OIDC deferred (ADR-0002).
- **No password-reset-via-email / MFA / password complexity rules in v1.** Min length 12, nothing else (ADR-0002 — NIST SP 800-63B rationale).

## Safety rule (non-negotiable)

> Every query sent to a ClickHouse cluster MUST pass through the SELECT-only parser AND run as a ClickHouse user with no write grants. **Two layers. Both required.** The parser is defense in depth; the grants are the backstop. If you find yourself disabling either, stop and escalate.

## Repo layout

- `backend/` — Python 3.12+, FastAPI, `uv`. Async-first. SQLAlchemy 2.0 async + psycopg 3 + Alembic for Postgres.
- `frontend/` — Next.js 16 (App Router), TypeScript (strict), pnpm (pinned via Corepack + `packageManager`), `src/` layout. Tailwind 4 (CSS-first, `@theme` directives) + the Kinetic Precision design system. See ADR-0007.
- `docs/` — Architecture, status, journal, decisions (ADRs), design system.
- `.design/` — Stitch export (spec artefact, committed).
- `.claude/` — Claude Code config: agents, skills, commands, hooks.

## Coding conventions

- **Python**: 3.12+, `ruff` (format + lint), `mypy --strict`, `pytest` + `pytest-asyncio`. Pydantic v2 at API boundaries.
- **TypeScript**: strict, no `any`. Server components by default, client only when needed.
- **UI is tokens-only.** Every UI element uses a token, a token-derived CSS variable, or a design-system component. **No hardcoded hex colours, no arbitrary `text-[14px]` Tailwind classes, no inline `style` except when animating a computed value.** If the tokens don't cover it, flag a design-system gap — don't improvise.
- **Icons**: self-hosted Material Symbols Outlined variable font. Not Lucide, not Google Fonts CDN (ADR-0006).
- **Commits**: Conventional Commits. `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`, `perf:`.
- **Branches**: `feat/*`, `fix/*`, `chore/*`, `docs/*`.
- **main is always deployable.**

## Where to get detailed guidance

Short CLAUDE.md on purpose — detail lives in skills. Load the relevant one from `.claude/skills/`:

- `python-backend` — FastAPI, Pydantic v2, SQLAlchemy 2.0 async, psycopg 3, Alembic, DI, errors, logging.
- `nextjs-frontend` — App Router, `src/` layout, server components, TanStack Query, forms, tokens-only rule, Material Symbols.
- `clickhouse` — ClickHouse patterns, `system.*` tables, parameterized queries, `sqlglot`-based parser.
- `testing` — pytest + Postgres & ClickHouse testcontainers (backend), Vitest + Playwright (frontend).
- `api-contracts` — OpenAPI → `@hey-api/openapi-ts` TS client, versioning.
- `security-review` — read-only enforcement, local auth (argon2 + sessions), input validation, encryption, secrets.
- `devops-deploy` — Docker, compose (backend, frontend, Postgres, ClickHouse), env vars, Alembic migrations.
- `docs-writing` — how to write internal-engineer docs.
- `performance` — when to profile, how to profile.
- `code-review` — reviewer checklist.
- `git-workflow` — commits, branches, PRs.
- `project-memory` — **load at session start; update before ending.**

## Project memory (read this every session)

The project keeps a shared brain in `docs/`:

- `docs/status.md` — current state. **Read at session start.** Update before ending.
- `docs/journal.md` — append-only log. Add an entry before ending any non-trivial task.
- `docs/decisions/` — ADRs for decisions worth remembering. Copy `0000-template.md` for a new one.
  - Current: 0001 Postgres · 0002 local auth · 0003 Alembic · 0004 `@hey-api/openapi-ts` · 0005 `sqlglot` parser · 0006 Material Symbols self-hosted · 0007 Next 16 + Tailwind 4.
- `docs/architecture.md` — system sketch. Keep it honest.
- `docs/design-system.md` — design tokens + component inventory (written in slice 1).

The `project-memory` skill describes the protocol in detail. Load it.

## Delegation

- If you are the main thread and the task has more than two steps, delegate to `orchestrator`.
- If you are `engineer`, scan skills before writing code. Don't guess — especially on SQLAlchemy 2.0 async + psycopg 3 + Alembic async; web-fetch current docs.
- If you are `reviewer`, never write files. Bash is read-only for you (see `.claude/agents/reviewer.md`).
