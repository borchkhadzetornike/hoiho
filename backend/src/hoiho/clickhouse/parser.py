"""SELECT-only parser — application-layer of hoiho's two-layer safety rule.

This is **the** safety-critical surface in the codebase. ADR-0005 frames the
decision (sqlglot AST + ClickHouse dialect, fail-closed on parse failure);
this module is the implementation. The companion belt — read-only ClickHouse
grants — is enforced at credential-registration time by
``hoiho.clickhouse.probe`` and at query time by the user's ``readonly=2``
session setting.

Acceptance contract
-------------------
``validate_select(sql)`` returns ``None`` if and only if EVERY check passes:

1. The input parses cleanly via sqlglot's ClickHouse dialect.
2. It contains exactly one statement (no trailing ``;`` + second statement).
3. The single top-level node is one of the allow-listed types
   (``Select`` or ``Describe`` for v1).
4. The AST contains no ``Insert``/``Update``/``Delete``/``Create``/``Drop``/
   ``Alter``/``TruncateTable``/``Detach``/``Grant``/``Revoke`` descendants.
5. The AST contains no ``Command`` node — sqlglot's fallback for any syntax
   it can't parse, which would also accept SYSTEM/RENAME/ATTACH/OPTIMIZE/
   SHOW/EXPLAIN. v1 trades SHOW/EXPLAIN support for the simpler "reject all
   Commands" rule. (Decision journaled 2026-04-23.)
6. After comment-stripping (round-trip through sqlglot), the canonical SQL
   does not contain ``SETTINGS``, ``INTO OUTFILE``, ``INTO DUMPFILE``, or
   ``FORMAT`` keywords. Belt against sqlglot silently dropping these
   clauses from the AST when the dialect lags ClickHouse syntax.

This SETTINGS-and-FORMAT total rejection is **stricter than ADR-0005** —
the ADR called for rejecting only capability-expanding settings. Reality
forced the wider rule: sqlglot's CH dialect drops the entire SETTINGS
clause from the AST in some positions (e.g. ``SELECT * FROM t SETTINGS
max_threads=4`` parses to a clean ``Select`` with no Settings node), so
"reject only ``readonly=0``" is unenforceable. Total rejection is the
only safe option until sqlglot surfaces SETTINGS structurally. See
journal entry 2026-04-23 ("slice 5 — parser") for the reasoning.

Anything else raises :class:`ReadOnlyViolation`. **There is exactly one
acceptance path through this function** (the implicit-None at the end of
``validate_select``); the invariant test enforces this structurally so a
future early ``return`` can't sneak in an accept.

Identifiers
-----------
``validate_identifier(s)`` validates database / table / column names that
must be interpolated into a query string (i.e. things that can't be
parameterised by ``clickhouse-connect``). The rule: ASCII letter/underscore
start, letters/digits/underscore body, max 64 chars. Stricter than
ClickHouse's grammar (which allows backtick-quoted exotics) — for v1, exotic
identifiers are out of scope.
"""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

# ---------- public exception ----------


class ReadOnlyViolation(Exception):
    """Raised by :func:`validate_select` for any rejected input.

    The message names the failing rule, never the offending fragment of SQL —
    callers may forward the message to API responses, and we don't want to
    echo a payload that an attacker could craft to inject log lines.
    """


# ---------- top-level allow-list ----------

# Exactly the AST node types that count as a "read" in v1. SHOW and EXPLAIN
# are deliberately excluded — sqlglot's CH dialect parses them as Command,
# which is also the fallback for unsupported syntax (SYSTEM, RENAME, ATTACH,
# OPTIMIZE, …). Allowing Command would re-open the door we're trying to
# shut. Revisit when sqlglot CH dialect grows real nodes for these.
_ALLOWED_TOP_LEVEL: frozenset[type[exp.Expression]] = frozenset(
    {
        exp.Select,
        exp.Describe,
        # ``UNION``, ``INTERSECT``, ``EXCEPT`` between SELECTs are valid
        # reads. The descendant scan below rejects writes inside them.
        exp.Union,
        exp.Intersect,
        exp.Except,
    }
)

# Forbidden descendant node types. If any of these appear anywhere in the
# AST — top-level, inside WITH, inside a subquery, inside UNION, inside
# anything — we reject. ``Command`` is in here for the same reason it's
# excluded from ``_ALLOWED_TOP_LEVEL``: if a Command ever shows up, we
# don't know what it is and we refuse to guess.
_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
    exp.Detach,
    exp.Grant,
    exp.Revoke,
    exp.Command,
)

# Capability-expanding / output-writing / format-controlling keywords.
# Checked AFTER comment-stripping (round-trip through sqlglot), so a comment
# containing the word ``SETTINGS`` is not a false positive.
#
# - ``SETTINGS`` — sqlglot drops the clause silently from the AST in some
#   positions, so the AST check can't catch ``SETTINGS readonly=0``.
# - ``INTO OUTFILE`` / ``INTO DUMPFILE`` — file-write side effect; sqlglot
#   parses some forms successfully without surfacing an Into node.
# - ``FORMAT`` — controls output framing. clickhouse-connect handles output
#   format on the HTTP side; user-supplied FORMAT is unnecessary and gives
#   us another silent-drop surface to worry about. Reject for v1.
_FORBIDDEN_KEYWORD_RE = re.compile(
    r"\b(?:SETTINGS|FORMAT|INTO\s+(?:OUTFILE|DUMPFILE))\b",
    re.IGNORECASE,
)

# ---------- identifier validation ----------

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_IDENTIFIER_MAX_LEN = 64


def validate_identifier(name: str) -> None:
    """Reject identifiers that don't match a strict allow-list.

    Used at every site that has to interpolate a user-supplied database /
    table / column name into a SQL string. Parameterisation via
    ``clickhouse-connect`` does not work for identifiers — only for values
    — so the validation is the only barrier. Combine with an existence
    check via ``system.*`` before actually using the name.

    Rule: must match ``^[A-Za-z_][A-Za-z0-9_]*$`` and be at most 64 chars.
    """
    if not isinstance(name, str):
        raise ReadOnlyViolation("identifier must be a string")
    if len(name) == 0 or len(name) > _IDENTIFIER_MAX_LEN:
        raise ReadOnlyViolation(
            f"identifier length must be 1..{_IDENTIFIER_MAX_LEN}"
        )
    if not _IDENTIFIER_RE.match(name):
        raise ReadOnlyViolation(
            "identifier must match ^[A-Za-z_][A-Za-z0-9_]*$ "
            "(letters/digits/underscore, leading non-digit)"
        )


# ---------- main validator ----------


def validate_select(sql: str) -> None:
    """Reject anything that isn't a single, write-free SELECT (or DESCRIBE).

    Raises :class:`ReadOnlyViolation` on any failure; returns ``None`` on
    accept. This function has **exactly one acceptance path** — the
    implicit ``None`` at the end. There are no early ``return`` statements;
    every check raises on failure or falls through. The invariant test
    ``test_parser_invariants`` verifies this with an AST walk.
    """
    if not isinstance(sql, str):
        raise ReadOnlyViolation("input must be a string")

    stripped = sql.strip()
    if not stripped:
        raise ReadOnlyViolation("input is empty")

    # Step 1: parse. sqlglot raises ParseError on unparseable input — we let
    # that surface as ReadOnlyViolation (fail-closed; better to reject a
    # legitimate-but-exotic SELECT than silently accept anything we can't
    # see the structure of).
    try:
        statements = sqlglot.parse(stripped, dialect="clickhouse")
    except (ParseError, TokenError) as exc:
        # TokenError covers lexer-level failures (unclosed strings, stray
        # backticks, etc.); ParseError covers grammar-level. Both = reject.
        raise ReadOnlyViolation(
            "could not parse input as ClickHouse SQL "
            "(file an issue if this is a legitimate SELECT)"
        ) from exc

    # Step 2: exactly one statement. sqlglot.parse returns ``[None]`` for an
    # input that consists only of comments / whitespace — that's also a
    # rejection (nothing meaningful to validate).
    real_statements = [s for s in statements if s is not None]
    if len(real_statements) == 0:
        raise ReadOnlyViolation("input contains no SQL statements")
    if len(real_statements) > 1:
        raise ReadOnlyViolation(
            "multi-statement input rejected — submit one query at a time"
        )

    statement = real_statements[0]

    # Step 3: top-level type must be in the allow-list.
    if type(statement) not in _ALLOWED_TOP_LEVEL:
        raise ReadOnlyViolation(
            f"top-level statement type {type(statement).__name__} is not "
            "permitted; expected SELECT (or DESCRIBE)"
        )

    # Step 4: no forbidden descendant types ANYWHERE in the AST. Catches
    # writes hidden inside CTEs, subqueries, unions, UDF bodies, etc.
    for node in statement.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise ReadOnlyViolation(
                f"AST contains a forbidden node: {type(node).__name__}"
            )

    # Step 5: round-trip the parsed AST back to SQL and scan the canonical
    # form for keywords that sqlglot is known to drop silently
    # (``SETTINGS``, ``INTO OUTFILE/DUMPFILE``, ``FORMAT``). Round-trip
    # discards comments, so a comment containing those keywords is not a
    # false positive — the original-input regex check would be brittle
    # there.
    canonical = statement.sql(dialect="clickhouse")
    if _FORBIDDEN_KEYWORD_RE.search(canonical):
        raise ReadOnlyViolation(
            "input contains a forbidden keyword "
            "(SETTINGS / FORMAT / INTO OUTFILE / INTO DUMPFILE)"
        )

    # Defence in depth: also scan the ORIGINAL input for INTO OUTFILE /
    # DUMPFILE in case sqlglot reshapes the canonical form. SETTINGS and
    # FORMAT can legitimately appear inside string literals (column values),
    # so we restrict the original-input regex to the file-output keywords
    # which have no business inside a value.
    if re.search(r"\bINTO\s+(?:OUTFILE|DUMPFILE)\b", stripped, re.IGNORECASE):
        raise ReadOnlyViolation(
            "INTO OUTFILE / INTO DUMPFILE rejected"
        )
