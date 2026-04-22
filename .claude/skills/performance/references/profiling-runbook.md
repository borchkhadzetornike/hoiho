# Profiling runbook

Step-by-step recipes. Pick the section for your symptom.

## Symptom: "the page feels slow to load"

1. Reproduce on a production build, not dev. (`pnpm --filter frontend build && pnpm --filter frontend start`.)
2. Open Chrome DevTools → Network tab. Hard-reload. Identify the slow request(s).
3. Two cases:
   - **An API call is slow** → jump to "an API endpoint is slow" below.
   - **The page itself is heavy** → DevTools → Performance tab → record the load. Look at the main-thread flamegraph. Long JS tasks? Bundle bloat? A Lighthouse run will confirm.
4. Fix. Re-measure. Write a journal entry with the numbers.

## Symptom: "this interaction feels laggy"

1. DevTools → Profiler (React DevTools) → Record → perform the interaction → Stop.
2. Look for:
   - Components that re-rendered and shouldn't have.
   - A single component with a long commit phase (> 16ms).
3. Typical fixes: stable prop references, narrower state (lift down), `React.memo` for a genuinely expensive leaf.
4. Re-record. Confirm the commit shrinks.

## Symptom: "an API endpoint is slow"

1. Confirm with a simple curl loop: `for i in $(seq 20); do time curl -s https://...; done`.
2. Add route-level timing (bracket the handler). Where is the time going — DB, auth, serialization?
3. If DB: jump to "a ClickHouse query is slow".
4. If serialization: check that the response isn't orders of magnitude bigger than expected. Pydantic model size / absence of pagination.
5. Profile under load with py-spy (see `performance` skill).
6. Fix, re-measure, journal.

## Symptom: "a ClickHouse query is slow"

1. Run `EXPLAIN ESTIMATE` on the query. Note `rows` and `bytes` it plans to read.
2. Run `EXPLAIN indexes=1` — is the expected index being used?
3. Check `system.query_log` for other runs of the same query shape. Is this slow always, or only now?
4. Check `system.parts` — is the target table fragmented (hundreds of active parts)?
5. Typical fixes:
   - Add a `WHERE` on primary key / partition key.
   - Narrow `SELECT` columns.
   - Move a filter from `WHERE` to `PREWHERE` (CH often auto-does this; rarely manual).
   - Materialized view for a repeated aggregation pattern.
6. Re-run `EXPLAIN ESTIMATE` — did `rows` drop?

## Symptom: "high memory usage"

Backend:

1. `ps aux | grep uvicorn` — RSS growing over time?
2. Drop a `tracemalloc` snapshot around a suspect code path. Diff two snapshots.
3. Most common cause: holding a large CH result in memory instead of streaming. Use `query_rows_stream` instead of `query`.

Frontend: rare in our shape. If a table renders 100k rows in the DOM, that's the problem — virtualise (`@tanstack/react-virtual`).

## Symptom: "CI is slow"

1. Identify the slow step from CI logs.
2. Tests: parallelise (`pytest -n auto`), split suites by folder, cache the testcontainer image.
3. Build: layer the Dockerfile so `pyproject.toml` / `pnpm-lock.yaml` changes don't invalidate everything else. Cache `~/.cache/uv` and the pnpm store between runs.

## General template for a profile session

- **Start time:** ...
- **Symptom + numbers:** "p95 = 1.2s, target 150ms."
- **Hypothesis:** "Full scan on X because no partition filter is passed through."
- **Test:** run with the filter applied manually.
- **Result:** "p95 = 80ms. Hypothesis confirmed."
- **Fix:** ...
- **Verification:** same measurement post-fix.
- **Journal entry:** write it up.

If you finish a session without numbers, you didn't profile — you guessed.
