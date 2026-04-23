# ADR 0008: SHOW and EXPLAIN deferred pending sqlglot ClickHouse dialect improvements

- **Status:** Accepted
- **Date:** 2026-04-23
- **Deciders:** Tornike, Claude Code
- **Refines:** [ADR-0005](0005-clickhouse-parser-sqlglot.md)

## Context

ADR-0005 specified the SELECT-only parser allow-list as `Select`, `With`-wrapping-Select, `Describe`/`Desc`, `Show`, and `Explain`. The first three landed cleanly in slice 5. `Show` and `Explain` did not, for reasons specific to sqlglot's ClickHouse dialect at version 30.6.0:

```python
import sqlglot
sqlglot.parse("SHOW TABLES", dialect="clickhouse")
# 'SHOW TABLES' contains unsupported syntax. Falling back to parsing as a 'Command'.
# -> [Command(...)]
```

`SHOW`, `SHOW CREATE TABLE`, `EXPLAIN`, and `EXPLAIN ESTIMATE` all parse to `exp.Command`. `Command` is sqlglot's catch-all for **any** syntax it can't recognise — so `SYSTEM RELOAD CONFIG`, `RENAME TABLE a TO b`, `ATTACH TABLE t`, `OPTIMIZE TABLE t` etc. produce the same node type. There's no `Show` / `Explain` AST node in the CH dialect we could allow-list against.

Allowing `Command` in the parser's top-level allow-list would re-open the door we built the parser to shut. Rejecting `Command` blocks SHOW/EXPLAIN as collateral damage. Both options are bad; we pick the one that's safe.

## Decision

For v1, the parser **rejects** `SHOW` and `EXPLAIN` along with every other statement that sqlglot's CH dialect emits as `Command`. ADR-0005's allow-list is narrowed accordingly: `Select`, `Describe` (incl. `Desc`), and the set-operator wrappers `Union` / `Intersect` / `Except`.

Path back to the ADR-0005 shape:

1. **Preferred — sqlglot adds real AST nodes for CH's SHOW/EXPLAIN.** Filed upstream as [tobymao/sqlglot#7548](https://github.com/tobymao/sqlglot/issues/7548). When the issue lands and we bump the sqlglot pin, the parser change is two lines: add `exp.Show` and `exp.Explain` to `_ALLOWED_TOP_LEVEL`, drop them from the `Command` rejection logic, add accept tests.
2. **Fallback — bespoke tokenisation for SHOW/EXPLAIN before sqlglot sees the input.** A small pre-pass that detects `^\s*(SHOW|EXPLAIN)\b` (after comment-stripping), validates the rest of the line against a tight ClickHouse-SHOW-grammar subset, and short-circuits the AST validator with an accept. Considered a last resort: it's the regex arms race ADR-0005 explicitly rejected for the main path, and we'd have to maintain it indefinitely.

## Alternatives considered

- **Allow `Command`.** Rejected: this is the failure mode the parser exists to prevent. `Command` is a wildcard — accepting it accepts SYSTEM, RENAME, ATTACH, OPTIMIZE, KILL, the works.
- **Inspect the raw `Command.this` text and accept iff it starts with `SHOW` / `EXPLAIN`.** Rejected. The `Command.this` is the literal source string after sqlglot gave up on parsing — it's not validated, can contain anything that follows the keyword (including a `;` and a second statement on the same line), and re-introduces the comment / quoting / multi-statement edge cases the AST approach was supposed to retire. Same arms race.
- **Switch to `sqlparse` or hand-rolled tokenisation just for SHOW/EXPLAIN.** Rejected for v1 — the gain is small (two statement forms), the surface area added is large (a second parser to keep in sync), and ADR-0005 already considered and rejected `sqlparse` as the core layer.
- **Accept the cost of running raw SHOW / EXPLAIN through ClickHouse with `readonly=2` and trust the grants.** Rejected: would violate the two-layer safety rule (CLAUDE.md § "Safety rule (non-negotiable)"). The parser layer must reject before the grant layer runs.

## Consequences

**Positive**

- Parser correctness is preserved — there's exactly one acceptance class (Select / Describe / set-op-wrapped Selects) and `Command` is a clean reject.
- Slice 5 ships on schedule; the SHOW/EXPLAIN limitation is documented and trackable.
- Upstream issue filed; if accepted there, our fix is mechanical.

**Negative**

- Users can't run `SHOW TABLES`, `SHOW CREATE TABLE x`, `EXPLAIN SELECT …`, or `EXPLAIN ESTIMATE …` through the query path until v2.
- Dashboards and any internal hoiho code that wanted to introspect cluster schema must use `system.*` tables instead of SHOW. Concretely:
  - `SHOW TABLES FROM db` → `SELECT name FROM system.tables WHERE database = {db:String}`
  - `SHOW CREATE TABLE db.t` → `SELECT create_table_query FROM system.tables WHERE database = {db:String} AND name = {t:String}`
  - `EXPLAIN ESTIMATE SELECT …` → no direct substitute; either accept the cost gate via `system.query_log` after the fact, or skip cost estimation in v1. Slice-6/7/8 briefs flagged accordingly (verification noted in `docs/status.md`).

**Follow-ups**

- Watch [sqlglot#7548](https://github.com/tobymao/sqlglot/issues/7548). When fixed and we bump the pin, restore SHOW/EXPLAIN allow-listing per the path-back-to-ADR-0005 step 1 above. Update this ADR's status to "Superseded by …" or add a follow-up ADR.
- Slices 6-8 must use `system.*` for any "tell me about the cluster" need; verified against the `skills/clickhouse` cheatsheet.

## Notes

The Command-fallback isn't ClickHouse-specific to sqlglot — `tobymao/sqlglot#6926` (Postgres `CREATE TRIGGER`) is the same shape. The pattern is "dialect grammar lags real-world syntax; fall back to Command and let the user deal with it". For most use cases that's fine; for SQL firewalling it's load-bearing.
