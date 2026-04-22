# ADR 0002: Local password auth + opaque Postgres sessions for v1

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

The original architecture assumed OIDC / SSO sign-in via a provider like Keycloak. The phase-1 spec cuts OIDC from v1 and replaces it with:

- Local passwords (argon2), two roles (`superuser`, `user`), no granular permissions.
- Initial superuser seeded from env vars if no superuser exists.
- Forced password change on first login (seeded user AND admin-reset user).
- Opaque server-side session cookies.
- Login rate limiting (5 failures / 15 min / IP+email) and audit logging of every attempt.

Rationale for cutting OIDC: the first audience is 5–20 internal engineers. Standing up an IdP — even a containerised Keycloak — is higher friction than issuing a password and telling them to change it. OIDC is a clear v2 add.

Rationale for specific design choices comes next.

## Decision

- **Password hashing:** `argon2-cffi` with default params (argon2id). No custom tuning until we have evidence to change it.
- **Sessions:** random 32-byte tokens (`secrets.token_urlsafe(32)` → 43 chars); the `sessions` table stores `sha256(token)` in a `token_hash` column — **never the raw token**. FK → `users`. Cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` when `HOIHO_COOKIE_SECURE=true` (default in prod). See § "Session token storage" below.
- **Session lifecycle:** new session row on login; DELETE on logout; `expires_at` set; `last_seen_at` updated on each authenticated request.
- **Password policy:** minimum length 12. **No** composition rules (no required mix of upper/lower/digit/symbol). No reuse history. No expiry.
- **Rate limit:** `slowapi`. Default `5 / 15 minutes`, keyed on `IP + email`, overridable via `HOIHO_LOGIN_RATE_LIMIT`. Failed login returns 401; over-limit returns 429. Neither response distinguishes "user doesn't exist" from "wrong password".
- **Audit log:** every login attempt (success and failure) writes a row to `audit_log` with `event_type`, optional `actor_user_id` (null on "unknown email"), IP, user-agent, timestamp, JSONB detail.
- **Seeding:** on startup, if `users` contains no `role='superuser'` row, insert one from `HOIHO_INITIAL_SUPERUSER_EMAIL` + `HOIHO_INITIAL_SUPERUSER_PASSWORD` with `must_change_password=true`. If those env vars are missing AND no superuser exists, the app refuses to start.
- **Forced change:** `must_change_password=true` is set on seed and on every admin-initiated reset. It's cleared **only** on a successful `/me/change-password` call. A user with the flag set can hit `/me/change-password` and `/auth/logout`; every other authenticated route returns 403.

## Session token storage (amendment, 2026-04-22)

This subsection amends the "Sessions" bullet in Decision above with storage-at-rest details. Decided before slice 2's first Alembic migration so the schema lands with the right shape.

- **Token shape:** generated via `secrets.token_urlsafe(32)` — 32 random bytes → 43-character URL-safe base64 string. 256 bits of entropy.
- **At-rest storage:** the `sessions` table stores `sha256(token)` in a `token_hash` column (`BYTEA(32)` or hex `TEXT` — pick whichever is more ergonomic for the SQLAlchemy mapping). `token_hash` is **indexed and unique**. The table keeps a separate UUID `id` primary key so other tables (`audit_log`, later) can FK to it without depending on the token.
- **Login path:** generate raw token → compute `token_hash = sha256(token)` → `INSERT INTO sessions (id, user_id, token_hash, expires_at, last_seen_at, created_at, ip, user_agent) VALUES (...)` → set the cookie to the **raw** token (never stored server-side).
- **Request path:** session middleware reads the cookie, computes `sha256`, joins `sessions` on `token_hash`, updates `last_seen_at`. The raw token is never written to disk or log.
- **Logout:** `DELETE FROM sessions WHERE token_hash = sha256(request_cookie_token)`.
- **Why not keyed HMAC or a slow hash (argon2 / bcrypt):** the raw token already has 256 bits of entropy — an offline brute-force attack against `sha256(token)` isn't feasible. HMAC with a secret adds key-management surface for no security gain; a slow hash would add ~100 ms to every authenticated request for no meaningful threat reduction. Plain `sha256` is the right tool.
- **Threat prevented:** a read-only Postgres compromise (logical replication leak, `pg_dump` exfiltration, SQLi that somehow escapes our grants, stolen backup) yields `token_hash` values — useless without the matching raw token in a browser cookie. Compared to storing raw tokens (which a dump-holder can replay directly), this is meaningful hardening at near-zero implementation cost.

## Alternatives considered

- **OIDC now.** Rejected for v1 — external IdP dependency for an internal tool with ≤20 users is more friction than it's worth. Re-open in v2.
- **JWT sessions (signed tokens, no DB lookup).** Rejected. JWTs can't be revoked server-side without a blacklist that defeats the point. With DB-backed sessions, revocation is `DELETE FROM sessions WHERE id = ...` and audit is trivial. DB lookup per request is negligible at our scale.
- **Password complexity rules** (require upper+lower+digit+symbol). Rejected — see rationale below.
- **Password reset via email.** Deferred. Implementing it properly needs an SMTP dep, token expiry, and rate-limiting on the reset endpoint — more than slice 2 needs. Admin-reset (superuser resets another user's password) is the v1 substitute.
- **MFA / TOTP.** Deferred. Not a priority for v1 internal tool; add in v2.

## Rationale: no password complexity rules (NIST SP 800-63B)

NIST Special Publication 800-63B ("Digital Identity Guidelines", rev. 2017 and still current in 2026) explicitly recommends against composition rules:

> "Verifiers SHOULD NOT impose other composition rules (e.g., requiring mixtures of different character types) on memorized secrets."

The reasoning: composition rules don't materially increase entropy — users respond predictably (`Password1!`, `P@ssw0rd`, trailing `!`) — and they reduce usability, which in turn pushes users toward reuse. NIST's contemporary guidance prioritises:

1. Long minimum length (we require 12 — NIST's lower bound is 8).
2. Checking candidate passwords against lists of known-compromised credentials.
3. Rate limiting, lockout, and audit (we have all three).
4. Not forcing periodic rotation without cause.

Item 2 (compromise-list check) is a genuine gap in our v1 and a v2 candidate — would mean integrating Pwned Passwords' k-anonymity API or bundling a word list. Deferred with intent.

**Explicit note to future-me:** the absence of composition rules is a deliberate design choice grounded in NIST guidance, not an oversight. Do not add "must contain digit" requirements back in without first reading NIST SP 800-63B §5.1.1.2.

## Consequences

**Positive**

- Zero external auth dependencies for v1.
- Server-side session revocation is trivial.
- Full login audit trail from day one.
- Password policy meets modern guidance without user-hostile complexity rules.

**Negative**

- Password reset via email isn't available in v1 — if a user forgets and the superuser is the only one who can reset, that's a support-ticket moment.
- Argon2 hashing is CPU-heavy by design; login latency includes a deliberate delay. At 5–20 users this is fine, but document the parameter choice so it doesn't surprise anyone.
- `slowapi` adds a small amount of middleware complexity; accepted.

**Follow-ups**

- `skills/security-review` updated with the local-auth checklist.
- Startup check that refuses to run if no superuser exists AND env vars are missing — implemented in slice 2.
- `must_change_password` persistence test explicitly covers the case where a session crashes mid-change (flag stays true until the change endpoint returns 200) — slice 2 test requirement from the brief.
- v2 roadmap items: OIDC, password reset via email, MFA, Pwned Passwords integration.
