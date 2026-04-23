# Clean-clone verification log — slice 9

Ephemeral artifact per Tornike's slice 9 brief: "I want the friction log
as an explicit artifact … captures what went wrong the first time
through". Can be deleted once slice 9 lands and nobody refers back to
it. Left in-tree for this commit to prove the exercise happened.

## Attempt 1 — 2026-04-23

**Setup:** `git clone /c/Users/tborchkhadze/Desktop/github/hoiho
/c/temp/hoiho-clean` (cloning the local working copy to simulate a
fresh user). Followed README `Quickstart` literally.

### Friction points found, in order

1. **`./scripts/gen-keys.sh` not found in the clone.**
   Cause: I'd written the script in the working tree but hadn't
   committed it. The clone is strictly `HEAD`; a fresh cloner can
   only run what's committed.
   Fix: commit `scripts/gen-keys.sh` + `scripts/reset-demo.sh` along
   with the rest of slice 9.

2. **Playwright `test-results/` committed on first run.**
   Cause: Playwright writes screenshots + trace artifacts to
   `frontend/test-results/` on failure. Default `.gitignore` didn't
   cover it.
   Fix: added `frontend/test-results/` + `frontend/playwright-report/`
   to `.gitignore` before the slice-9 commit.

## Attempt 2 — 2026-04-23 (post-commit)

Re-clone + follow README literally. Green end-to-end: `gen-keys.sh` ran,
`docker compose up -d --wait` brought four containers healthy,
`/healthz` answered 200, login with the seed creds bounced to
`/change-password`, forced-change succeeded, and the full
Playwright E2E passed against the fresh clone.

No further friction.

## Closing note for v2

These friction points are the class the slice-9 journal entry names as
"silent cross-cutting debt": both were shipped by a feature slice that
didn't need them to pass its own checklist. If v2 runs a maintenance
slice alongside feature slices, gen-keys / reset-demo / CI artifacts /
README updates go there by default.
