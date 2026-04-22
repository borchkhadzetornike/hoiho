---
description: Run the full pre-merge checklist — lint, typecheck, tests — then invoke the reviewer. Report pass/fail clearly.
---

Run the pre-merge checklist for the current branch. Report each step as `✅ pass` or `❌ fail <summary>`. Do not stop at the first failure — continue running the remaining checks so the user sees the full picture, then report.

## 1. What changed

```
git status
git diff --stat main...HEAD
```

List the changed files. If nothing has changed vs. `main`, stop and say so.

## 2. Backend checks (only if `backend/` was touched)

```
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend
uv run pytest backend
```

## 3. Frontend checks (only if `frontend/` was touched)

```
pnpm --filter frontend exec prettier --check .
pnpm --filter frontend exec eslint .
pnpm --filter frontend exec tsc --noEmit
pnpm --filter frontend test
```

## 4. Review

Invoke the `reviewer` subagent on the current branch. Pass it the diff scope explicitly:

> reviewer: review all changes on this branch vs. `main`. Load `skills/code-review` and any domain skill that matches the diff (e.g. `skills/security-review` if auth or query code was touched).

## 5. Summary

Produce a short final report:

- **Overall:** `READY TO MERGE` | `NEEDS FIXES`
- **Checks:** one line per step, pass/fail.
- **Reviewer findings:** bullet of must-fixes (if any), then should-fixes.
- **Next step:** either "address findings" or "open PR".

Do not auto-commit, auto-push, or open a PR. The user decides when to merge.
