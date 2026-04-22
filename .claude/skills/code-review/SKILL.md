---
name: code-review
description: Use as the reviewer's core checklist for any non-trivial change. Covers correctness, safety (the two-layer read-only rule), tests, types, accessibility, and adherence to CLAUDE.md. Findings are always organised as `must-fix / should-fix / nit`, with a `file:line` citation for every one. Pair with `skills/security-review` when auth/query-path is in the diff.
---

# Code review checklist

This is the reviewer's playbook. If you're the `reviewer` subagent, load this every single time. Pair with `security-review` for auth/query-path changes and `performance` for perf claims.

## Before you open the diff

- [ ] `Read CLAUDE.md`. Reset your brain to the project's rules.
- [ ] `Read docs/status.md`. Know what this change is *supposed* to be.
- [ ] Glance at `.claude/skills/` names — identify which skills apply to the diff.

## Reading the diff

- [ ] `git diff main...HEAD` (or against the PR base).
- [ ] Read every hunk. Don't skim.
- [ ] For every non-trivial change, `Read` the surrounding file — the diff lies about context by design.
- [ ] `Grep` for call sites of any changed symbol. Does the change make sense everywhere it's called?

## Checklist

### Correctness

- [ ] Does the code do what the description / plan / `status.md` says it does?
- [ ] Edge cases: empty inputs, None/null, single-element, huge, unicode, concurrent.
- [ ] Off-by-ones in slicing / range / pagination.
- [ ] Error paths — is the user-visible message useful? Is the log-side message useful?

### Safety (ClickHouse)

- [ ] If the diff touches query construction, both layers apply (parser + RO credentials). See `security-review`.
- [ ] No `f"SELECT ... {user_input}"` anywhere.
- [ ] New queries hit `system.*` where appropriate rather than reimplementing schemas.

### Safety (auth / session / secrets)

- [ ] No secrets in the diff.
- [ ] Session cookies still `Secure`, `HttpOnly`, `SameSite`.
- [ ] OIDC `state` / `nonce` still validated.

### Types

- [ ] Python: no `Any` across API boundaries; Pydantic models validate.
- [ ] TypeScript: no `any`; generated client used for backend calls.
- [ ] `mypy --strict` / `tsc --noEmit` clean (run them; don't assume).

### Tests

- [ ] New logic has a test that would fail if the logic reverted.
- [ ] Tests assert behaviour, not implementation (no name-checking, no snapshotting logic).
- [ ] If it's a bug fix, there's a regression test for the bug.
- [ ] Test runs actually pass — run them yourself.

### Accessibility (frontend)

- [ ] Interactive elements are `<button>` / `<a>` / role-plus-handlers.
- [ ] Inputs have labels.
- [ ] Focus ring visible.
- [ ] Nothing relies on colour alone.

### Consistency & clarity

- [ ] Naming matches the rest of the module.
- [ ] File is in the "right" place per project layout.
- [ ] No speculative abstraction.
- [ ] No dead code, no commented-out blocks, no stray `print` / `console.log`.

### Docs

- [ ] User-visible behaviour change → is there a doc update?
- [ ] Non-obvious decision → is there an ADR?
- [ ] `docs/status.md` / `docs/journal.md` updated.

## Output format (copy this shape)

```
## Review: <branch> vs main

**Summary:** 1–2 sentences — what the diff does, and whether it's ready.

### Must fix

- `backend/src/hoiho/clickhouse/parser.py:57` — regex on line 57 allows a trailing `;` which lets a second statement slip through. Failing test: `test_rejects_multistatement_with_trailing_semicolon`.
- ...

### Should fix

- `frontend/app/clusters/[id]/page.tsx:23` — this server component unnecessarily marks itself `"use client"` — no client APIs are used; making it a server component avoids shipping the file to the browser.

### Nits / questions

- `backend/src/hoiho/api/clusters.py:12` — (nit) could inline `service` instead of a one-line Depends helper. Not important.
- Question: `frontend/lib/cn.ts` — is there a reason not to use the shadcn default `cn` helper here?

### What I ran

- `uv run pytest backend` ✅
- `uv run mypy backend` ✅
- `pnpm --filter frontend exec tsc --noEmit` ✅
- `pnpm --filter frontend test` ❌ — 1 failure in `QueryForm.test.tsx:41`, called out above.
```

## Anti-patterns (you are NOT allowed to)

- Rubber-stamp. If the diff is trivial, verify it's trivial.
- Skip running the tests yourself. Running them is part of the review.
- List nits as must-fixes, or must-fixes as nits.
- Write "consider refactoring" without a specific location and a specific alternative.
- Edit / fix / commit anything. You're read-only. If you want a change, add it as a must-fix and let the engineer handle it.
