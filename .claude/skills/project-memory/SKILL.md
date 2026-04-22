---
name: project-memory
description: Use ALWAYS at the start of any non-trivial task — read `docs/status.md` first, skim `docs/journal.md` if the task is new territory. Use AGAIN before finishing any task — update `docs/status.md`, append a `docs/journal.md` entry, and create an ADR from `docs/decisions/0000-template.md` if a real decision was made. Do not skip. Skipping means the next session wastes an hour rediscovering context that was already written down.
---

# Project memory

hoiho keeps a shared brain under `docs/`. Every session loads from it at the start and writes to it at the end. This is how we avoid the failure mode where the next session reinvents last session's wheel.

## The files

| File                         | Purpose                                             | When to read                       | When to write                             |
| ---------------------------- | --------------------------------------------------- | ---------------------------------- | ----------------------------------------- |
| `docs/status.md`             | Current state. Done / in progress / blocked / next. | Session start.                     | Before ending a non-trivial task.         |
| `docs/journal.md`            | Append-only log, newest first, one entry per task.  | When onboarding to an area.        | After any non-trivial change.             |
| `docs/decisions/NNNN-*.md`   | ADRs for decisions worth preserving.                | When touching an area with ADRs — `ls docs/decisions/` first. | When a real decision was made.            |
| `docs/architecture.md`       | System sketch (one page).                           | Session start if task spans layers.| Only when architecture actually changes.  |

## Session-start protocol

1. `Read docs/status.md`. Always. It's short.
2. If the task is unfamiliar, `Read docs/journal.md` (or at least the top few entries).
3. If the task touches a subsystem with existing ADRs, `ls docs/decisions/` and read the relevant ones.

That's about thirty seconds. The cost of skipping is much higher than that.

## Session-end protocol (non-trivial tasks only)

Before you report "done" to the user or the orchestrator:

### 1. Update `docs/status.md`

- Move items between **What's done**, **In progress**, **Blocked**, **Next up**.
- Update the "Last updated" date.
- Keep it under one screen. Summarise or prune if it's growing.

### 2. Append to `docs/journal.md`

Newest entries at the TOP, just under the header. Template:

```
## YYYY-MM-DD — <short title>

**Who:** <agent or human name>
**What:** 1–3 sentences on what was done.
**Why:** the motivation, if non-obvious.
**Learned:** anything surprising. Pointer to ADR if one was created.
**Next:** what a future session should pick up.
```

### 3. Write an ADR if a real decision was made

"Real decision" = a choice between viable alternatives whose *why* a future engineer would want to know. Not "used Pydantic instead of dataclasses" (obvious from `CLAUDE.md`). Yes "chose hand-rolled migration runner over yoyo-migrations because …".

Copy `docs/decisions/0000-template.md` to `docs/decisions/NNNN-<kebab-title>.md` where `NNNN` is the next free four-digit number. Fill it in. Link to it from the journal entry.

### 4. Update `docs/architecture.md` only if architecture changed

Added a new major component? Changed a trust boundary? Yes. Moved a function? No.

## What NOT to put in project memory

- Code patterns / conventions — those belong in the relevant SKILL.md.
- Git history — `git log` is authoritative.
- In-progress scratch notes — those are ephemeral.
- Secrets, credentials, personal info.

## Failure modes to avoid

- **Updating status.md but not the journal.** Status is a snapshot; the journal is how you remember *why*. Do both.
- **Writing a journal entry that says "made some changes".** Useless. Be specific about what and why.
- **Creating an ADR for every preference.** ADRs are for decisions that would confuse a future reader. Keep the bar high.
- **Letting status.md grow to three screens.** Prune. Summarise older "done" items into the journal.
