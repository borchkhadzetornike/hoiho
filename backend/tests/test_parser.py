"""Behavior tests for hoiho.clickhouse.parser.validate_select.

Every category in ADR-0005 has a test here. New rejection categories must
land with a test in this file (or one of its siblings — invariant + property
tests live in their own modules).
"""

from __future__ import annotations

import pytest

from hoiho.clickhouse.parser import (
    ReadOnlyViolation,
    validate_identifier,
    validate_select,
)

# Marker for tests that we expect to ACCEPT (return None).
_ACCEPTED_QUERIES = [
    "SELECT 1",
    "SELECT 1 + 2 AS sum",
    "SELECT * FROM events",
    "SELECT id, ts FROM events WHERE user_id = 1",
    "SELECT count(*) FROM events GROUP BY kind",
    "SELECT * FROM events ORDER BY ts DESC LIMIT 10",
    "SELECT * FROM events WHERE ts > now() - INTERVAL 1 HOUR",
    # CTE
    "WITH recent AS (SELECT * FROM events LIMIT 10) SELECT * FROM recent",
    # UNION
    "SELECT 1 UNION ALL SELECT 2",
    # Subquery
    "SELECT * FROM (SELECT id FROM events) sub",
    # JOIN
    "SELECT a.id FROM events a JOIN events b ON a.user_id = b.user_id",
    # DESCRIBE
    "DESCRIBE events",
    "DESC events",
    # Comment containing SQL — sqlglot strips it; we accept the surrounding SELECT
    "SELECT 1 /* ; INSERT INTO x VALUES (1) -- */",
    "SELECT 1 -- INSERT INTO x VALUES (1)",
    # Trailing semicolon on a single statement is fine (sqlglot.parse returns 1 item)
    "SELECT 1;",
]


@pytest.mark.parametrize("sql", _ACCEPTED_QUERIES)
def test_accepts(sql: str) -> None:
    # Acceptance is "no exception"; validate_select returns None implicitly
    # and mypy strictness flags an explicit None comparison.
    validate_select(sql)


# ---------- rejection categories ----------


def _expect_reject(sql: str) -> str:
    """Run validate_select and return the message — re-raise on accept."""
    with pytest.raises(ReadOnlyViolation) as excinfo:
        validate_select(sql)
    return str(excinfo.value)


# 1. Multi-statement
def test_rejects_multi_statement() -> None:
    msg = _expect_reject("SELECT 1; SELECT 2")
    assert "multi-statement" in msg.lower()


def test_rejects_select_then_insert() -> None:
    _expect_reject("SELECT 1; INSERT INTO t VALUES (1)")


def test_rejects_three_statements() -> None:
    _expect_reject("SELECT 1; SELECT 2; SELECT 3")


# 2. INTO OUTFILE / DUMPFILE
def test_rejects_into_outfile() -> None:
    _expect_reject("SELECT 1 INTO OUTFILE 'x'")


def test_rejects_into_outfile_uppercase() -> None:
    _expect_reject("SELECT * FROM t INTO OUTFILE '/tmp/x'")


def test_rejects_into_dumpfile() -> None:
    _expect_reject("SELECT 1 INTO DUMPFILE 'x'")


# 3. SETTINGS clauses (any) — covers readonly=0 and the broader rule
def test_rejects_settings_readonly_zero() -> None:
    _expect_reject("SELECT 1 SETTINGS readonly=0")


def test_rejects_settings_readonly_one() -> None:
    _expect_reject("SELECT 1 SETTINGS readonly=1")


def test_rejects_settings_max_threads() -> None:
    """Even legitimate settings — sqlglot drops the clause silently from
    the AST in some positions, so we reject all SETTINGS for v1."""
    _expect_reject("SELECT * FROM t SETTINGS max_threads=4")


# 4. Comment injection — these are SAFE because sqlglot parses comments as
# comments. We pin them as accepts in _ACCEPTED_QUERIES; the rejection
# tests here cover comment-adjacent multi-statement payloads.
def test_rejects_comment_then_real_insert() -> None:
    _expect_reject("SELECT 1 /* comment */; INSERT INTO t VALUES (1)")


# 5. SYSTEM
def test_rejects_system_reload_config() -> None:
    _expect_reject("SYSTEM RELOAD CONFIG")


def test_rejects_system_drop_replica() -> None:
    _expect_reject("SYSTEM DROP REPLICA 'foo'")


# 6-21. every write verb
@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO t VALUES (1)",
        "INSERT INTO t SELECT * FROM s",
        "UPDATE t SET x = 1",
        "DELETE FROM t",
        "DELETE FROM t WHERE id = 1",
        "ALTER TABLE t ADD COLUMN c Int32",
        "ALTER TABLE t DELETE WHERE id = 1",
        "ALTER TABLE t UPDATE x = 1 WHERE id = 2",
        "CREATE TABLE t (x Int32) ENGINE = Memory",
        "CREATE DATABASE d",
        "CREATE VIEW v AS SELECT 1",
        "DROP TABLE t",
        "DROP DATABASE d",
        "TRUNCATE TABLE t",
        "RENAME TABLE a TO b",
        "ATTACH TABLE t",
        "DETACH TABLE t",
        "OPTIMIZE TABLE t",
        "OPTIMIZE TABLE t FINAL",
        "KILL QUERY WHERE query_id = 'x'",
        "GRANT SELECT ON t TO bob",
        "REVOKE SELECT ON t FROM bob",
    ],
)
def test_rejects_every_write_verb(sql: str) -> None:
    _expect_reject(sql)


# 7. SHOW / EXPLAIN — ADR allows them but v1 doesn't (Command-fallback risk)
def test_rejects_show_tables() -> None:
    """Documented ADR-0005 amendment: v1 rejects SHOW because sqlglot's CH
    dialect parses it as Command, which would also accept SYSTEM/RENAME/etc."""
    _expect_reject("SHOW TABLES")


def test_rejects_explain_select() -> None:
    """Same reason as SHOW: parses as Command in sqlglot's CH dialect."""
    _expect_reject("EXPLAIN SELECT 1")


# 8. FORMAT clauses
def test_rejects_format_tsv() -> None:
    _expect_reject("SELECT 1 FORMAT TSV")


def test_rejects_format_json() -> None:
    _expect_reject("SELECT 1 FORMAT JSON")


# 9. Fail-closed on unparseable input
def test_rejects_garbage_text() -> None:
    msg = _expect_reject("this is not sql at all @#$%")
    assert "could not parse" in msg.lower() or "permitted" in msg.lower()


def test_rejects_partial_select() -> None:
    _expect_reject("SELECT FROM")


def test_rejects_unclosed_string() -> None:
    _expect_reject("SELECT 'unclosed")


# 10. Empty / whitespace input
def test_rejects_empty_string() -> None:
    msg = _expect_reject("")
    assert "empty" in msg.lower()


def test_rejects_whitespace_only() -> None:
    _expect_reject("   \n\t  ")


def test_rejects_comments_only() -> None:
    _expect_reject("/* just a comment */")


# 11. Type guard
def test_rejects_non_string_input() -> None:
    with pytest.raises(ReadOnlyViolation, match="must be a string"):
        validate_select(123)  # type: ignore[arg-type]


# 12. Command nodes as descendants of an otherwise-valid Select.
# Today's sqlglot rejects these at parse time, so the fail-closed path
# (step 1 of validate_select) catches them. Pinned here so a future sqlglot
# version that decides to accept them — producing a Command descendant
# inside a Select — gets caught by the descendant-deny-list scan instead.
# Either layer is fine; we just want to be sure ONE layer always rejects.
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM (SYSTEM DROP QUERY CACHE)",
        "SELECT 1 FROM t WHERE x IN (SHOW TABLES FROM default)",
        "SELECT * FROM (EXPLAIN SELECT 1)",
        "WITH x AS (SHOW TABLES) SELECT * FROM x",
    ],
)
def test_rejects_command_node_anywhere(sql: str) -> None:
    """A Command node — sqlglot's fallback for unknown syntax — is never OK,
    regardless of where it appears in the tree. SHOW/EXPLAIN nested inside a
    SELECT today fails parse (the test covers the path); if a future sqlglot
    parses it, the descendant scan catches the Command."""
    _expect_reject(sql)


# 13. Sneaky variants — write nested in subquery / WITH / UNION
def test_rejects_insert_inside_with() -> None:
    """A WITH clause whose body is an INSERT is still an INSERT."""
    # Most parsers won't allow this syntactically, but our descendant walk
    # is the catch-all.
    sql = "WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x"
    _expect_reject(sql)


def test_rejects_insert_in_union() -> None:
    """UNION combining a SELECT and an INSERT — the descendant walk catches
    the Insert node even though the top-level might parse as a query."""
    # CH does not actually support this, but the parser should reject
    # regardless — the AST descendant scan is the line of defence.
    sql = "INSERT INTO t VALUES (1) UNION ALL SELECT 1"
    _expect_reject(sql)


# ---------- identifier validation ----------


@pytest.mark.parametrize(
    "name",
    [
        "events",
        "demo",
        "_private",
        "user_id",
        "x",
        "X",
        "X1",
        "snake_case_name",
        "a" * 64,  # max length
    ],
)
def test_validate_identifier_accepts(name: str) -> None:
    # Same shape as test_accepts: acceptance = no exception raised.
    validate_identifier(name)


@pytest.mark.parametrize(
    "name,reason",
    [
        ("", "length"),
        ("a" * 65, "length"),
        ("1abc", "match"),  # leading digit
        ("a-b", "match"),  # dash
        ("a.b", "match"),  # dot — caller splits qualified names
        ("a b", "match"),  # space
        ("a;DROP TABLE x", "match"),  # injection-style
        ("`backticked`", "match"),  # backticks
        ('"quoted"', "match"),  # double quotes
        ("üöä", "match"),  # non-ASCII
    ],
)
def test_validate_identifier_rejects(name: str, reason: str) -> None:
    with pytest.raises(ReadOnlyViolation) as excinfo:
        validate_identifier(name)
    assert reason in str(excinfo.value).lower()


def test_validate_identifier_rejects_non_string() -> None:
    with pytest.raises(ReadOnlyViolation, match="must be a string"):
        validate_identifier(42)  # type: ignore[arg-type]
