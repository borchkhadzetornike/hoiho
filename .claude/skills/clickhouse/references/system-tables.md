# `system.*` cheat sheet

Common read-only questions and the query that answers them. All queries are safe under `readonly=2`.

## Databases & tables

**List databases (excluding system):**
```sql
SELECT name
FROM system.databases
WHERE name NOT IN ('system', 'INFORMATION_SCHEMA', 'information_schema')
ORDER BY name
```

**List tables in a database:**
```sql
SELECT name, engine, total_rows, total_bytes
FROM system.tables
WHERE database = {db:String}
ORDER BY name
```

**Describe a table's columns (no rows scanned):**
```sql
SELECT name, type, default_kind, default_expression, comment
FROM system.columns
WHERE database = {db:String} AND table = {tbl:String}
ORDER BY position
```

Equivalent with more detail:
```sql
DESCRIBE TABLE {db:Identifier}.{tbl:Identifier}
```
(Use `Identifier` binding for names — the driver quotes them safely.)

## Size & parts

**Active data size per table:**
```sql
SELECT
  database,
  table,
  sum(rows) AS rows,
  sum(bytes_on_disk) AS bytes,
  formatReadableSize(sum(bytes_on_disk)) AS size
FROM system.parts
WHERE active AND database = {db:String}
GROUP BY database, table
ORDER BY bytes DESC
```

**Parts per table (hotspot for fragmentation issues — read-only check):**
```sql
SELECT database, table, count() AS part_count
FROM system.parts
WHERE active
GROUP BY database, table
HAVING part_count > 100
ORDER BY part_count DESC
```

## Replication

**Replica health (only meaningful for Replicated engines):**
```sql
SELECT database, table, is_leader, is_readonly, absolute_delay, queue_size
FROM system.replicas
ORDER BY absolute_delay DESC
```

**Stuck entries in the replication queue:**
```sql
SELECT database, table, type, num_tries, last_exception
FROM system.replication_queue
WHERE num_tries > 0
ORDER BY num_tries DESC
LIMIT 50
```

## Mutations

**In-progress mutations:**
```sql
SELECT database, table, mutation_id, command, create_time, parts_to_do
FROM system.mutations
WHERE NOT is_done
ORDER BY create_time
```

## Query state

**Currently running queries:**
```sql
SELECT query_id, user, elapsed, read_rows, read_bytes, memory_usage,
       substring(query, 1, 120) AS q
FROM system.processes
ORDER BY elapsed DESC
```

**Query history (only if `query_log` is enabled):**
```sql
SELECT event_time, query_duration_ms, read_rows, memory_usage, user,
       substring(query, 1, 120) AS q
FROM system.query_log
WHERE event_time > now() - INTERVAL 1 HOUR
  AND type = 'QueryFinish'
ORDER BY event_time DESC
LIMIT 100
```

Check existence first; not every cluster enables it:
```sql
SELECT 1 FROM system.tables WHERE database='system' AND name='query_log'
```

## Topology

**Cluster node list (requires operator-configured `remote_servers`):**
```sql
SELECT cluster, shard_num, replica_num, host_name, port, is_local
FROM system.clusters
ORDER BY cluster, shard_num, replica_num
```

## Cost estimation

**Before running a big query, ask the engine how expensive it'll be:**
```sql
EXPLAIN ESTIMATE
SELECT ...
```
Returns rows-to-read and bytes-to-read per table. A useful gate for surfacing warnings in the UI.

## Useful settings (reads only)

Read-only-safe to include in `client.query(..., settings={...})`:

- `max_execution_time=30` — hard wall-clock cap.
- `max_result_rows=100000` — cap the rows returned to hoiho.
- `max_result_bytes=1048576000` — 1 GiB result cap.
- `readonly=2` — set at the session level; refuses even setting changes.

Do **not** add settings that expand capabilities (e.g. `allow_experimental_*`, `readonly=0`).
