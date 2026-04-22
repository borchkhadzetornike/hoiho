---
description: Given a feature description, produce a written implementation plan. No code.
argument-hint: <feature description>
---

You have been asked to produce an implementation plan for:

$ARGUMENTS

Do not write any application code. Produce a plan only. Before writing it:

- Read `CLAUDE.md` and `docs/status.md`.
- `Glob .claude/skills/*/SKILL.md` and skim descriptions.
- `Read` any file you intend to name in the plan before naming it.

## The plan must include

### 1. Goal

One or two sentences. What does "done" look like for the user?

### 2. Skills to load

Name the specific `.claude/skills/<name>` skills any worker will need. Be opinionated — prefer naming one too many over one too few.

### 3. Files to touch

A concrete list. For each: the path, whether it's a new file or an edit, and a one-line summary of the change.

### 4. Order of work

Numbered steps. Note which steps are independent (can run in parallel) and which are sequential.

### 5. Tests

What tests are needed, at which layer (unit / integration / e2e). Identify anything testable via `testcontainers` vs. anything that has to be mocked.

### 6. Risks & open questions

- What's uncertain?
- What assumptions are we making?
- What could break existing behaviour?
- Is the two-layer read-only safety rule affected?

### 7. Definition of done

A short, honest checklist. Be specific about which file, test, or behaviour has to be true before merging.

---

Keep the plan under one page. If it grows past that, the task is too big — break it into a "phase 1" plan and call out "phase 2" as out of scope.
