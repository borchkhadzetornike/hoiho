---
name: security-review
description: Use proactively when reviewing or writing code that touches ClickHouse query paths, local auth (password hashing, sessions), cluster-config storage & encryption, input validation at API boundaries, rate limiting, or dependency additions. Loaded by `reviewer` whenever any of those areas are in the diff. Covers the two-layer read-only rule, local-auth hardening, and hoiho's threat model.
---

# Security review

Security in hoiho is not a separate concern bolted on — it's the point of the product. If writes leak through to ClickHouse, or an attacker gets a valid session, hoiho is worse than useless.

Load `references/threat-model.md` for the fuller picture. This file is the operational checklist.

## The non-negotiable rule (again)

> Every query MUST pass through the SELECT-only parser AND run as a ClickHouse user with no write grants. Two layers.

If a change removes, weakens, or bypasses either layer, that's a **must-fix blocker**. No exceptions, no flags, no "temporary" escape hatches. Parser is `sqlglot`-based, ClickHouse dialect — see ADR-0005 and `skills/clickhouse`.

## Review checklist

### 1. Query path

- [ ] Every `clickhouse-connect` client constructed in the codebase passes `settings={"readonly": 2, "max_execution_time": …}`.
- [ ] Every query has been through `hoiho.clickhouse.parser.validate_select(...)` first, *including* dashboard queries hardcoded to hit `system.*`.
- [ ] Parameter binding for all user input — no f-strings, no `%`, no `.format()`.
- [ ] Identifiers validated via regex AND existence-checked via `system.*` before interpolation.
- [ ] `FORMAT` clauses set by hoiho, not by the user.

### 2. Input validation

- [ ] Request Pydantic models use `ConfigDict(extra="forbid")`.
- [ ] String fields have `min_length` / `max_length`.
- [ ] Numeric fields have `ge` / `le` where meaningful.
- [ ] Enums are `Literal[…]` / `Enum` subclasses, not free strings.
- [ ] Path/query params typed; no `Dict[str, Any]` bodies.

### 3. Local auth (argon2 + sessions)

- [ ] Passwords hashed with argon2 via `argon2-cffi`. Never plaintext. Never SHA-anything at rest.
- [ ] Password policy: min length 12, **no other complexity rules** (ADR-0002; NIST SP 800-63B rationale). Don't add uppercase/digit/symbol requirements "for good measure" — ADR explains why.
- [ ] `must_change_password` flag flipped on:
  - Initial superuser seed
  - Admin-initiated password reset
  And cleared only on a successful self-initiated password change.
- [ ] `must_change_password` is **persistent across sessions** — even if the user force-quits the browser mid-change, the flag stays true until the change endpoint returns 200.
- [ ] Session cookie: `HttpOnly`, `Secure` (in prod via `HOIHO_COOKIE_SECURE`), `SameSite=Lax`.
- [ ] Session rows in Postgres: the `token_hash` column stores `sha256(token)` — **never the raw token**. Token generated via `secrets.token_urlsafe(32)` (43 chars, 256 bits of entropy). `expires_at` set. Session rotated on login (new token, new row). See ADR-0002 § "Session token storage".
- [ ] Logout revokes the session row (DELETE).
- [ ] `/auth/login`, `/auth/logout`, `/me/change-password` are not rate-limit-exempt; login has `slowapi` (5 failures per 15 min per IP+email by default).
- [ ] Audit log row on every login attempt — success AND failure — with timestamp, IP, user-agent. Failed login does NOT disclose whether the email exists.
- [ ] Initial superuser seeding refuses to start the app if **no superuser exists AND** `HOIHO_INITIAL_SUPERUSER_*` env vars are missing.
- [ ] Role-gated endpoints (`/users*`, cluster write operations) enforce role at the dependency level, not via ad-hoc `if` in the handler.

### 4. Cluster credentials

- [ ] Stored in Postgres encrypted with Fernet; key from `HOIHO_DB_ENCRYPTION_KEY` (env / KMS in prod), not DB file perms.
- [ ] Never sent to the frontend. Not in a GET response, not in an error detail.
- [ ] Redacted in any log that includes cluster config.
- [ ] "Test connection" grant-audit check fails loudly if the configured user has any write grant (not just INSERT — the brief: "If any write grant exists, this check fails loudly with the specific grant flagged").
- [ ] Fernet key rotation is **out of scope for v1** and documented as such — don't add partial rotation code "just in case".

### 5. Secrets

- [ ] `.env` / `.env.local` in `.gitignore` (they are).
- [ ] No hardcoded keys, tokens, or passwords anywhere in the diff. In tests, use fixtures.
- [ ] Environment variables listed in `config.py` with explicit defaults or marked `Required`.

### 6. Dependencies

- [ ] Any new dep has a stated reason. Prefer the stdlib.
- [ ] Licence compatible (MIT / Apache / BSD fine; GPL flag for discussion).
- [ ] Maintained (recent commits, not archived).
- [ ] Pinned in `pyproject.toml` with a version range consistent with the rest of the project.

### 7. Logging

- [ ] No plaintext passwords. No cluster `ro_password`. No session tokens.
- [ ] No user PII unless explicitly needed for audit.
- [ ] Partial / truncated SQL for user queries + `query_id`, not full bodies.
- [ ] Error paths log an ID and stack trace; users see the ID only.

### 8. CORS / headers

- [ ] CORS origins are an explicit allowlist from `HOIHO_ALLOWED_ORIGINS`. No `*` in prod config.
- [ ] CSP: `default-src 'self'` + what we actually need (Material Symbols is self-hosted, so no `fonts.gstatic.com`).
- [ ] `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`.

### 9. Rate limiting

- Login: 5 failures per 15 min per IP+email (slowapi).
- Query submission (future): lightweight per-user rate limit on `/queries`. Not a WAF.
- Don't confuse the two — login is auth-side; query limits are abuse/DoS-side.

### 10. Error messages

- [ ] User-visible errors don't leak schema, query internals, or stack traces.
- [ ] Don't distinguish "no such email" from "wrong password" in the login error.
- [ ] Server-side logs contain full detail.

## ClickHouse-specific SQL-injection patterns

These must all fail. The parser (sqlglot-based) rejects them; the RO grants back it up:

- `SELECT 1; INSERT INTO t VALUES (1)` — multi-statement.
- `SELECT 1 INTO OUTFILE '/etc/passwd'` — parser rejects `INTO OUTFILE`/`DUMPFILE`.
- `SELECT 1 SETTINGS readonly=0` — parser rejects capability-expanding settings.
- `SELECT * FROM system.one /* ; DROP … */` — comment injection; AST-level rejection.
- Any AST shape that smuggles a write statement past the walk (CTEs, subqueries, unions, set-operations). Property tests (Hypothesis) synthesise candidate ASTs and assert every forbidden-node-type raises; the defence is structural, not tied to any specific known-today variant.
- Backtick-quoted identifier with embedded statement — identifier validator rejects anything outside the safe character set before interpolation.

Every one of these is in the parser's test suite. See ADR-0005 for the failure mode that choosing `sqlglot` over regex prevents.

## Dependencies to watch

- `sqlglot` — load-bearing. Pin a version; upgrade deliberately.
- `argon2-cffi` — mature, used widely; fine.
- `cryptography` — keep current for CVEs.
- `slowapi` — small and maintained; ok.
- YAML loaders — always `yaml.safe_load`, never `yaml.load`.
- Template engines — we probably don't need one server-side.
