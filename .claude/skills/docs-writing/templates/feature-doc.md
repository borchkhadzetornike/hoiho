# <Feature name>

> Status: <Alpha / Beta / GA> — <YYYY-MM-DD>

## What

One or two sentences. What does this feature let a user do? Resist the urge to describe implementation here.

## Why

Why does this exist? What pain does it fix? Link to the original request / journal entry / ADR if there is one.

## How (user-facing)

Walk through the user's path, with screenshots or code blocks. "Click this → see that → run this." Short.

If the feature has a CLI or HTTP surface, show the exact call:

```bash
curl -X GET https://hoiho.internal/api/clusters/abc/databases
```

```json
{
  "databases": ["default", "analytics", "events"]
}
```

## Scope & non-scope

- **In scope:** ...
- **Out of scope (today):** ...

## Operational notes

- **Metrics / logs:** what to watch. "`hoiho_query_duration_ms` histogram; the p95 should stay under 500ms."
- **Failure modes:** what happens if the cluster is slow, unreachable, returns an error. Is the failure user-visible? Is it logged?
- **Rate limits / caps:** any hard limits in effect (`max_execution_time`, row caps).

## Related

- **Code:** `backend/src/hoiho/api/<file>.py`, `frontend/app/<path>/page.tsx`.
- **ADRs:** `docs/decisions/NNNN-<slug>.md`.
- **Journal entries:** `docs/journal.md` — search for the feature name.

## Open questions

- Things we haven't decided yet.
- Things a user might ask that we don't yet support.
