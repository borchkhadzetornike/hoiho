# ADR 0005: `sqlglot` for the SELECT-only parser

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

hoiho's safety story is *two-layer*: application-level parse-and-reject + ClickHouse-level read-only grants. The parser is the application layer. Design-of-the-parser is the single most security-critical decision in the codebase — if the parser silently accepts a write-capable input, the grant layer is the only thing between hoiho and a prod-cluster mutation.

Three approaches to the parser were realistic:

1. **Regex matchers** on the raw SQL string.
2. **Tokenisation via `sqlparse`** with custom rules on the token stream.
3. **Full AST parsing via `sqlglot`** with a ClickHouse dialect, inspecting the parsed tree.

## Decision

Use **`sqlglot`** with its ClickHouse dialect. Parse each user-submitted SQL string into an AST and reject if **any** of the following hold:

- The input parses to more than one statement (checked *before* considering the top-level node).
- The top-level node is not one of: `Select`, `With` wrapping `Select`, `Describe` (aka `DESC`), `Show`, `Explain`.
- The AST contains any `Into` node with `OutFile` or `DumpFile` target (including inside `WITH`, subqueries, or unions).
- Any `Settings` clause references a setting that expands capability — concretely, `readonly=0`, `readonly=1` (allows reads with side-effect settings, banned by our rule), or any setting in a hoiho-maintained denylist (`allow_experimental_*`, `max_partitions_per_insert_block`, etc.; denylist committed as a test fixture).
- Any descendant node is of a forbidden statement type: `Insert`, `Update`, `Delete`, `Create`, `Drop`, `Alter`, `Truncate`, `Rename`, `Attach`, `Detach`, `Optimize`, `Kill`, `Grant`, `Revoke`, `System`, or any CH-specific write variant that the dialect knows about.
- Any identifier is malformed by our rules (before we interpolate it into a parameterised query, identifiers are validated separately).

The parser lives at `backend/src/hoiho/clickhouse/parser.py` and exposes one function, `validate_select(sql: str) -> None`, which raises `ReadOnlyViolation` on any rejection. Every clickhouse-connect call site in the codebase goes through it — including the hardcoded dashboard queries — so coverage is uniform.

## Alternatives considered

- **Regex matchers.** Rejected. The failure mode is well-documented: comment injection, odd quoting, multi-statement with trailing semicolons, and capability-expanding settings clauses all defeat regex approaches unless the regex is continuously hardened as new edge cases surface. That treadmill is the entire reason parser libraries exist.
- **`sqlparse`.** Rejected as the core layer. `sqlparse` is a tokeniser — it produces a flat-ish token stream without a real AST. You can rebuild an AST from tokens but you're re-implementing a parser. It also has no ClickHouse dialect knowledge, so `FORMAT TSV` / `INTO OUTFILE` / `SETTINGS` need bespoke handling. Fine as a normalisation pass *before* sqlglot if we ever need one; not the core.
- **Write our own parser.** Rejected. Weeks of work for a dependency we'd then have to maintain forever, competing against battle-tested libraries.

## Failure mode this prevents

A regex-based validator will, sooner or later, accept something like:

```sql
SELECT 1 /* ; INSERT INTO events VALUES (1) -- */
```

…because the "`;`" inside what looks like a C-style comment is trivially present for the regex but absent for the lexer. sqlglot parses the comment as a comment and the remainder as a single `SELECT` statement — no misclassification possible. Similarly:

```sql
SELECT 1 SETTINGS readonly = 0
```

…slips past a regex that searches for keyword-style prefixes. sqlglot exposes it as a `Settings` node whose value is inspectable.

We prefer a correctness argument (the AST *structurally can't contain* a write we'd miss) to an ongoing arms race of regex patches.

## Consequences

**Positive**

- AST-level validation is correct by construction for the failure modes above.
- ClickHouse dialect support means we understand CH-specific statements (`SYSTEM`, `KILL`, various `ATTACH` variants) without custom handling.
- One call site (`validate_select`) for the whole codebase; uniform test coverage.
- sqlglot is MIT-licensed, widely adopted, actively maintained.

**Negative**

- sqlglot is a non-trivial Python dependency. Pinned in `pyproject.toml`; upgrades reviewed deliberately.
- sqlglot's ClickHouse dialect, like any third-party dialect, occasionally lags new ClickHouse syntax. Mitigation: the parser fails *closed* — unparseable input is treated as a rejection, not accepted. Users get "couldn't parse that; file an issue if it's legitimate" instead of a silent pass.
- Parsing adds a few milliseconds to each query. At our scale (dashboards + ad-hoc SELECTs, not a query service at 1k rps) this is invisible.

**Follow-ups**

- Test suite covers every item in the `skills/security-review` "ClickHouse-specific SQL injection patterns" list — plus property-based tests (Hypothesis) over the grammar for additional coverage.
- The fail-closed behaviour is exercised by a test that feeds unparseable garbage and expects `ReadOnlyViolation`.
- A `docs/runbooks/parser-upgrades.md` (later) captures the regen-and-test procedure when sqlglot is upgraded.
