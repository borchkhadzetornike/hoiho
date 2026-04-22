---
name: git-workflow
description: Use when committing, branching, writing PR descriptions, or writing commit messages for hoiho. Covers Conventional Commits, branch naming, PR template, and commit-message style. Load before any commit that isn't a throwaway. Boring on purpose — the less time this takes, the more time goes into the code.
---

# Git workflow

Boring on purpose. The less time this takes, the more time goes into the code.

## Branches

- `main` — always deployable. Merges happen via PR.
- Feature branches: `feat/<kebab-slug>` — new user-visible behaviour.
- Bug fixes: `fix/<kebab-slug>` — fixes a reported bug.
- Chores: `chore/<kebab-slug>` — deps, CI, tooling, config.
- Docs: `docs/<kebab-slug>` — docs-only changes.

No personal prefixes (`tb/...`). The type prefix is enough.

## Commit messages — Conventional Commits

```
<type>(<scope>)?: <short summary>

<body — optional, wrap at 72 cols>

<footer — optional; BREAKING CHANGE, Refs, Co-authored-by>
```

### Types

| Type        | When                                               |
| ----------- | -------------------------------------------------- |
| `feat`      | New user-visible behaviour                         |
| `fix`       | Bug fix                                            |
| `chore`     | Deps, CI, config, tooling                          |
| `docs`      | Docs-only changes                                  |
| `refactor`  | Restructure without behaviour change               |
| `test`      | Tests only                                         |
| `perf`      | Perf improvement with measurement                  |

### Scope (optional)

Useful when the change is localised: `feat(clickhouse-parser): ...`, `fix(frontend-forms): ...`. If unclear, skip it.

### Summary line

- Imperative, not past tense: "add select-only parser", not "added select-only parser".
- No trailing period.
- Under ~70 chars.
- Focus on *what*, not *how*. "add X" / "fix Y" / "rename Z to W".

### Body

- Explain **why**, since the *what* is usually obvious from the diff.
- Mention non-obvious tradeoffs.
- Link to an ADR or issue if relevant.

### Example

```
feat(clickhouse): reject multi-statement input in select parser

A user-submitted query that sneaks a second statement past our parser
defeats the application layer of the two-layer safety rule. Add a
pre-parse scan for top-level `;` and run the parser per segment.

Refs: docs/decisions/0007-query-parser-design.md
```

## PR descriptions

Use this template (the `/ship` command does not open a PR — you do that manually when ready):

```
## Summary

<1–3 bullets. What this PR does. Match the journal entry.>

## Why

<1–2 sentences. What problem / feature.>

## How

<If non-obvious, a 3–5-sentence walkthrough of the approach. Skip if trivial.>

## Test plan

- [ ] `uv run pytest backend`
- [ ] `uv run mypy backend`
- [ ] `pnpm --filter frontend exec tsc --noEmit`
- [ ] `pnpm --filter frontend test`
- [ ] Manual: <the user-visible flow you tested>

## Risks / follow-ups

- <anything the reviewer should pay attention to>
- <anything we're punting to a follow-up PR>

## Related

- ADR: <link if any>
- Journal: <docs/journal.md entry>
```

## Things we do NOT do

- Force-push to `main`. Ever.
- `git rebase -i` on a branch that someone else has pulled.
- Amend a commit after pushing (instead: new commit, fix-forward).
- `git commit --no-verify`. If a hook fails, fix the issue.
- Single-commit "WIP" PRs without a meaningful message. Write the message you'd want to read a year from now.
- Squash merges that collapse a meaningful history into `update frontend`. If intermediate commits are valuable, keep them.

## When using `gh`

- `gh pr view` — read-only, fine.
- `gh pr create` — only when the user has asked you to open a PR.
- `gh pr merge` — never without explicit user approval for that specific PR.
- `gh pr comment` — fine for sharing structured output (but check the content isn't sensitive first).

## When in doubt

Make a new commit. It's cheap. Destructive history-rewriting is not.
