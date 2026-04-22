# Journal

Append-only log. Newest entries at the top. One entry per session or significant task.

## Entry format

```
## YYYY-MM-DD — short title

**Who:** name / agent
**What:** 1–3 sentences on what was done.
**Why:** the motivation, if non-obvious.
**Learned:** anything surprising, or a pointer to an ADR.
**Next:** what a future session should pick up.
```

---

## 2026-04-22 — slice 0 complete: bootstrap + config realignment

**Upstream rough edge — `clickhouse-connect` `[async]` extra:** version 0.15.1's README documents `pip install clickhouse-connect[async]` and `clickhouse_connect.get_async_client()`, but 0.15.1's PyPI metadata does **not** publish an `async` extra (provides only `sqlalchemy, numpy, pandas, polars, arrow, orjson, tzlocal`). `uv` silently tolerates the phantom extra but pulls nothing extra. The async wrapper lives in the **base** package — `pip install clickhouse-connect` is enough. `pyproject.toml` reverted to bare `clickhouse-connect` to match reality.

**Async path for slice 5:** use `clickhouse_connect.get_async_client(...)` — a thread-pool wrapper with the same signature as `get_client`, awaitable methods. Official async entry point; do **not** hand-roll an `asyncio.to_thread()` wrapper. `skills/clickhouse` § "Async usage" captures the pattern.

**Migration flag — `clickhouse-connect` 1.0.0:** `get_async_client()` is provisional. The 1.0 release will retire the "create sync, wrap" pattern in favour of a native async constructor. When 1.0 drops, plan for a one-file rewrite at the CH client factory (`backend/src/hoiho/clickhouse/client.py`, created in slice 5). Tracked here so it doesn't get lost.

**Test stack pin:** `pytest` pinned to `~=8.3` in `pyproject.toml`. `pytest 9.0` shipped ~1 week ago; `pytest-asyncio` compatibility with pytest major bumps has historically been the spiciest part of the Python test ecosystem. Revisit in v2 when pytest-asyncio 1.3+ has soaked.

**Frontend stack bumped — ADR-0007:** Next 15 + Tailwind 3 → Next 16.2.4 + Tailwind 4.2.4 (CSS-first via `@theme`). Removes the token-duplication our tokens-only rule would have carried. `skills/nextjs-frontend` rewritten for Tailwind-4 CSS-first semantics. `CLAUDE.md` + `docs/architecture.md` updated. Fallback path captured in ADR-0007 if a critical plugin turns out v3-only.

**Next 16 auto-generates `AGENTS.md` + `frontend/CLAUDE.md`** during scaffold. Kept as-is (they flag Next-16 training-data drift and point agents at `node_modules/next/dist/docs/` — useful). Repo-root `CLAUDE.md` remains authoritative; frontend-scoped CLAUDE.md augments it via Claude Code's hierarchy.

**Slice 1 follow-up — text fonts are self-hosted too:** Space Grotesk + Inter via `next/font/local` (WOFF2 in `frontend/public/fonts/`). ADR-0006's no-Google-Fonts-CDN rule extends from icons to all fonts. CNA 16's default scaffold uses `next/font/google` (Geist) at build time — remove Geist in slice 1.

**Slice 1 follow-up — dark mode needs `color-scheme: dark`:** add `color-scheme: dark` to `:root` in `globals.css` alongside `@custom-variant dark (&:where(.dark, .dark *));`. Without it, native form controls (selects, scrollbars, date pickers) render in light theme and look out of place against the dark app chrome.

**Slice 0 step 20 batching protocol:** land every file edit in a single coherent batch (tokens, tsconfig tightening, vitest+setup, prettier config, cn.ts, api/.gitkeep, Dockerfile, .dockerignore, health route, placeholder page rewrite, placeholder test, Geist removal). Then run steps 21–24 verifications ONCE at the end. Do NOT run verifications between partial edits — half-written states (e.g. `vitest.config.ts` present but `src/test/setup.ts` missing) produce confusing failures that aren't real.

**Slice 0 step 20 scope adjustment:** the `"packageManager": "pnpm@10.33.1"` pin landed **before step 15** (not at step 20). Reason: Corepack needs to read it at install time to use the right pnpm version for lockfile resolution. Adding it at step 20 would mean the lockfile gets produced with a default-Corepack pnpm and then we'd re-install to normalize. Pre-install placement is cleaner.

**`skills/testing` is stale re: Vitest 4.** The skill was written assuming Vitest ≤3. Vitest 4 introduced small config-shape changes — custom environments now use `viteEnvironment` instead of `transformMode`; `coverage.all` was removed (coverage defaults to covered-only files); some plugin-API shifts. Slice 0's `vitest.config.ts` and `src/test/setup.ts` were written against the Vitest 4 migration guide and environment docs; the skill doc wasn't updated. **Refresh `skills/testing` before slice 2 writes any real test** — check Vitest 4's current migration guide + environment reference at write-time. Basic `test.environment: "jsdom"`, `setupFiles`, and `globals` shape is unchanged in v4 so slice 0's minimal config is fine.

**Frontend stack resolved versions (slice 0, post steps 15–19):** Next 16.2.4 · React 19.2.4 · Tailwind 4.2.4 (via `@tailwindcss/postcss`) · Vitest 4.1.5 · `@vitejs/plugin-react` 6.0.1 · jsdom 29.0.2 · `@testing-library/react` 16.3.2 · `@testing-library/jest-dom` 6.9.1 · ESLint 9.39.4 + `eslint-config-prettier` 10.1.8 · Prettier 3.8.3 · `@hey-api/openapi-ts` 0.96.1 (exact) · clsx 2.1.1 · `tailwind-merge` 3.5.0 · TypeScript 5.9.3. 572 packages in lockfile; pnpm 10.33.1 pinned via `packageManager`.

**Corepack on Windows:** `corepack enable pnpm` fails on Windows when Node is installed under `C:\Program Files\nodejs\` (admin-only write permission for shim creation). Workaround used this session: `npx -y pnpm@10.33.1 <cmd>` which caches pnpm per-user via npm's exec. Inside the frontend Dockerfile, `corepack enable pnpm` works fine (container filesystem is writable). Future dev-host setup runbooks should document the npx fallback for Windows developers without admin rights.

**Host Node upgraded mid-session:** Vitest 4 + its rolldown bundler require Node `^20.19.0 || >=22.12.0`; host was Node 20.18.0 (one patch shy) so step 23 initially failed with `ERR_REQUIRE_ESM` on `std-env`. Host upgraded to **Node v25.9.0** (npm 11.12.1). Test then passed. Docker container is `node:22-alpine` which already satisfied — the gap was host-local only. Setup runbook (slice 9) will document Node 22+ as the host minimum.

**Wrap-up — slice 0 green end-to-end.**

Verification on host + Docker Desktop:

- Backend: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy --strict src/hoiho tests`, `uv run pytest` — all green. Three tests pass: one `/healthz` smoke test + two `HOIHO_ALLOWED_ORIGINS` regression tests pinning the pydantic-settings `NoDecode` fix.
- Frontend: `pnpm type-check` (tsc --noEmit with `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes`), `pnpm lint` (ESLint 9 flat config + eslint-config-prettier), `pnpm test` (Vitest 4), `pnpm build` (Next 16 Turbopack production build) — all green. One placeholder vitest test pass.
- `docker compose up -d` from clean → four healthy containers. Backend `/healthz` + `/readyz` both 200 (meaning SQLAlchemy 2.0 async + psycopg 3 → Postgres 16 works end-to-end). Frontend `/api/health` 200; root `/` serves HTML with `<html class="dark">`. ClickHouse `hoiho_ro` answers `SELECT count() FROM demo.events` → 1000. `hoiho_rw` reachable (kept explicitly for slice 5's grant-audit negative test).

Image digests (tags can be re-pushed, digests can't — this is the pinned state):

- `postgres:16-alpine` → `sha256:108b27c919e6e7bc124350fb265deea9adac58e118eade428c6d1ad44b90debe` (~276 MB)
- `clickhouse/clickhouse-server:26.3` → `sha256:c189947ff826b3eeabc8683fc0b41c737cc5cf8dd34c31558628774b56e34b93` (~887 MB)
- `hoiho-backend:latest` (local build) → `sha256:1fa2993af134bab6153ef5ecbbca9d5414977d9c715bfc0a90fa15ce133a5719` (~243 MB)
- `hoiho-frontend:latest` (local build) → `sha256:a50ad8188ebb7cc0f24b5fed38405ada81b6763173f72cfc32e9b2eb4655e8a1` (~517 MB)

Handoff to slices 1 + 2:

- **Slice 1 (design foundation)** — specific follow-ups already flagged above: self-hosted Space Grotesk + Inter via `next/font/local`; `color-scheme: dark` on `:root` so native form controls theme correctly; refresh `skills/testing` before slice 2 writes any real test. Plus: replace `globals.css`'s minimal stub (`:root { --background; --foreground }`) with the full Stitch token set; replace `@media (prefers-color-scheme)` with class-based `@custom-variant dark (&:where(.dark, .dark *));`; build out `src/components/ui/` from the `.design/` component inventory.
- **Slice 2 (auth spine)** — first Alembic migration lands `users`, `sessions`, `audit_log`. Explicit test requirement from Tornike: "`must_change_password` persists across a crashed session" regression. slowapi rate limit already configurable via `HOIHO_LOGIN_RATE_LIMIT` (default `5/15minutes`). Initial-superuser seed refuses to start if both vars missing AND no superuser exists.
- Slice 3 → 9 remain sequential.

Reviewer-loop note for future slices: the harness denied `Bash` in custom `subagent_type` agents throughout this slice, so the `orchestrator → engineer → reviewer` delegation couldn't run. Work was driven from the main thread. If `.claude/settings.local.json` can grant subagent `Bash` (or the harness policy changes), the full agent loop is usable again from slice 1 onward without any code changes on our side.

## 2026-04-22 — initial scaffolding

**Who:** Claude Code (orchestrator/engineer), with Tornike driving.
**What:** Created the Claude Code configuration tree (`.claude/agents`, `.claude/skills`, `.claude/commands`, `.claude/settings.json`, `.claude/hooks`), project conventions in `CLAUDE.md`, architecture sketch in `docs/architecture.md`, and this journal. Three generalist agents (orchestrator, engineer, reviewer) and twelve skills covering backend, frontend, ClickHouse, testing, contracts, security, deploy, docs, perf, review, git, and project-memory.
**Why:** Thin-agents + fat-skills-library setup so that adding a new capability means dropping a `SKILL.md`, not writing a new agent. Skills auto-load on relevant tasks; agents stay few and stable.
**Learned:** Skill frontmatter supports a `paths` field for path-scoped auto-loading — deliberately not using it yet; we'll revisit once there's a real codebase and we can see which skills would benefit. Hook commands receive JSON on stdin with `tool_input.file_path`, not as an env var — wrapped the formatter logic in `.claude/hooks/*.sh` scripts rather than inlining in `settings.json`.
**Next:** Scaffold backend (`uv init backend`) and frontend (`pnpm create next-app frontend`), then implement the first vertical slice: list databases / tables from a single registered cluster.
