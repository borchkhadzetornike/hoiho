---
name: performance
description: Use when there is a MEASURED performance problem (a slow query, a laggy page, a high server latency). Covers when to profile (only after measurement), how to profile Python (py-spy) and Next.js (React Profiler, Lighthouse), and ClickHouse query tuning basics. Do NOT load this for speculative optimization.
---

# Performance

The first rule: **don't**. Write clear code. Measure when something feels slow. Only then open this skill.

Premature optimisation wastes time and adds complexity that's expensive to remove.

## When to profile

Profile when **one of these is true**:

- A user reports "this is slow".
- A metric crossed a threshold (page LCP > 2.5s, API p95 > 500ms, query > `max_execution_time`).
- A load test surfaced a regression.

Do **not** profile because:

- "I feel like this could be faster."
- "This function is called a lot." (Maybe it's already fast.)
- "The code is ugly." (Refactor for clarity, not speed.)

Measurement first. Always.

## Backend: Python

### Quick timing

```python
import time
t0 = time.perf_counter()
result = await slow_thing()
log.info("slow_thing", extra={"elapsed_ms": (time.perf_counter() - t0) * 1000})
```

Good for bracketing a single operation. Not a profiler.

### Sampling profiler: py-spy

Non-intrusive; attaches to the running process. No code changes.

```bash
# Record 30 seconds of flamegraph from the running uvicorn
py-spy record --pid $(pgrep -f uvicorn) --duration 30 --output flame.svg
```

Open the SVG. Wide flame = hot. Start with the widest box that's *your* code, not the framework.

### Profile under load

```bash
py-spy record --pid $(pgrep -f uvicorn) -o flame.svg --subprocesses &
# drive load, e.g. with hey or k6
hey -n 1000 -c 20 https://localhost:8000/clusters/abc/databases
```

### Tracing slow requests

FastAPI middleware that logs duration per route; switch to a real tracer (OpenTelemetry) only if the problem warrants it. v1 probably doesn't.

## Frontend: Next.js

### Lighthouse

From Chrome DevTools → Lighthouse → "Analyze page load". Run against a production build (`pnpm --filter frontend build && pnpm --filter frontend start`), not `next dev`.

Target v1: LCP < 2.5s, CLS < 0.1, INP < 200ms on a mid-range device.

### React Profiler

Open DevTools → Profiler tab → record an interaction. Look at the flamegraph. Common wins:

- A component re-rendering every keystroke because of a new object reference in a parent prop.
- A `useEffect` that fires too often.

Fix with: stable references (`useMemo`, `useCallback`), lifting state down, `React.memo` — *only* for components the profiler proves are a problem.

### Bundle size

```bash
pnpm --filter frontend exec next build
```

Next prints per-route bundle sizes. If one jumps, add `@next/bundle-analyzer` and inspect.

- Prefer dynamic imports for heavy client-only components (`next/dynamic`, `{ ssr: false }`).
- Watch for accidentally importing a server-only lib into a client component.

## ClickHouse

### First: system.query_log (post-hoc)

`EXPLAIN` is a great profiling tool when you're driving ClickHouse directly — but **hoiho's parser rejects `EXPLAIN` in v1** (ADR-0008). For perf work *through* hoiho, run the query, then introspect:

```sql
SELECT query_duration_ms, read_rows, read_bytes, memory_usage, query
FROM system.query_log
WHERE event_time > now() - INTERVAL 10 MINUTE
  AND type = 'QueryFinish'
  AND query_id = {qid:String}
```

`hoiho` writes a `query_id` for every dispatched query; the audit log carries it. That's the lookup path.

For ad-hoc profiling on a cluster you have direct access to (clickhouse-client or a DBA console), the EXPLAIN reference below still applies. The hoiho query path doesn't see it.

### EXPLAIN reference (direct cluster access only)

```sql
EXPLAIN ESTIMATE SELECT ...
EXPLAIN PIPELINE SELECT ...
EXPLAIN indexes=1 SELECT ...
```

If `rows` in `EXPLAIN ESTIMATE` is 10⁹ and your query is slow, it's scanning the world. Add a `WHERE` on the primary key / partitioning key.

### Then: system.query_log (broader perf scan)

```sql
SELECT query_duration_ms, read_rows, read_bytes, memory_usage, query
FROM system.query_log
WHERE event_time > now() - INTERVAL 10 MINUTE
  AND type = 'QueryFinish'
  AND query_duration_ms > 1000
ORDER BY query_duration_ms DESC
LIMIT 20
```

(If the cluster has `query_log` enabled — check.)

### Common CH query wins

- **Filter on the primary key / partitioning key.** If not possible, question the data model.
- **`PREWHERE`** for large filters on compressed data. CH often does this for you; sometimes it needs a nudge.
- **Avoid `SELECT *`** on wide tables — only select what you need.
- **`FINAL`** is expensive (deduplication at read time). Avoid in user queries if the data model can be fixed.
- **`UNION ALL`** is usually faster than repeated `JOIN`s. Not always.
- **Aggregation functions.** `uniqCombined` is cheaper than `uniqExact`; approximate quantiles beat exact.

See [references/profiling-runbook.md](references/profiling-runbook.md) for a step-by-step recipe.

## Reporting a performance finding

When you find something, report:

- **What was measured.** "p95 of `GET /clusters/{id}/databases` was 1.2s over 10 minutes under 5 rps."
- **What the profiler showed.** Attach the flamegraph or the key stack.
- **The fix proposed.** What and why.
- **Expected win.** "Should drop p95 to ~150ms — the hot path is a full-table scan that an index on `(database, name)` would fix."
- **How we'll verify.** The same measurement, post-fix.

Without these, "make it faster" rounds to "tinker with the code until I feel better".
