---
name: docs-writing
description: Use when writing or updating any documentation in hoiho — user-facing docs, READMEs, inline code comments, feature docs, runbooks, or anything under `docs/`. Covers audience (internal engineers), example-first style, and when to write vs. when not to. Pairs with `templates/feature-doc.md`.
---

# Writing docs for hoiho

## Audience

Internal engineers. 5–20 of them. They read fast, skip headers, and skim code examples. Write for them, not for an SEO index.

## What "good docs" look like here

- **Short.** A one-screen page beats a five-screen page.
- **Example first.** Show the shape before explaining the philosophy.
- **Specific.** Name the file, the function, the env var. Never "some config".
- **Honest.** If something is half-done, say so, and link to the tracking item.

## When to write a doc

- Someone asked the same question twice in chat.
- A non-obvious decision was made (then it's an ADR, not a doc — see `project-memory`).
- A setup step has more than three commands.
- Behaviour diverges from what you'd guess from the code.

## When NOT to write a doc

- The code is self-explanatory (good names + small functions).
- The doc would duplicate `CLAUDE.md` or a skill.
- It's a one-off note — put it in the journal instead.
- It's a decision — put it in an ADR.

## Layout

```
docs/
├── architecture.md        # system sketch (one page)
├── status.md              # project state
├── journal.md             # append-only log
├── decisions/
│   ├── 0000-template.md
│   └── NNNN-<slug>.md     # ADRs
└── <feature>/             # per-feature docs when they exist
    └── README.md
```

User-facing docs (how to use hoiho as an end user — run a query, register a cluster) go under `docs/user/` when they're written. For v1 they're mostly in the top-level `README.md`.

## Feature docs

Use `templates/feature-doc.md` as the skeleton for a new feature doc. It covers: what, why, how (example), operational notes (metrics, failure modes), and links to code and ADRs. Copy the template, fill it in, delete prompts that don't apply.

## Inline comments

Default: **none**.

Write a comment only when the *why* is non-obvious:

- A hidden constraint. (`# CH's Replicated engine requires...`)
- A subtle invariant. (`# Must come before .close() — see ADR-0007.`)
- A workaround for a specific bug. (`# Workaround for clickhouse-connect #234`)
- Behaviour that would surprise a reader.

Do **not** write comments that:

- Restate what the code does. (`# Increment i by 1`)
- Reference the current PR or issue. ("Added for ticket #42" — rots fast; goes in the PR body / commit message / journal.)
- Say "TODO" without a linked item. Either do it, file an issue, or delete the thought.

## Docstrings

For public functions, a one-line docstring is often enough. Two or three lines if the parameters or error cases are non-obvious. No multi-paragraph essays.

```python
def validate_select(sql: str) -> None:
    """Raise ``ReadOnlyViolation`` if ``sql`` is not a permitted read-only statement."""
```

If you feel the urge to write a long docstring, ask whether the function is doing too much and should be split.

## Markdown style

- Headings in sentence case ("Read-only enforcement", not "Read-Only Enforcement").
- Code fences with language tags (` ```python`, ` ```tsx`).
- Links use text, not raw URLs: `[the ClickHouse docs](https://...)`, not bare URLs.
- Lists are short. If a list is past ~10 items, it's probably a table.

## Diagrams

- ASCII diagrams are fine and preferable — they survive rendering anywhere, work in diffs, and can't drift from a separate binary.
- For anything more complex, Mermaid inside a code fence.
- Never a PNG / SVG you can't regenerate from source in the repo.

## Linking

- Link to files with backticks: `` `backend/src/hoiho/clickhouse/parser.py` ``.
- Link to lines only when you're sure the line won't move: e.g. in a journal entry for an ongoing investigation. Not in `architecture.md`.
- Cross-link aggressively between docs (architecture ↔ ADR ↔ journal entry). One-way links rot faster.
