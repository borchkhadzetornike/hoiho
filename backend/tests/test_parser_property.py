"""Property-based tests over the SQL grammar — the "we can't enumerate
every variant by hand" coverage layer.

Two properties:

1. **Random valid SELECTs accept.** We synthesise SELECTs from a small
   hand-rolled grammar (column lists × table names × WHERE / GROUP BY /
   ORDER BY / LIMIT permutations) and assert ``validate_select`` accepts
   every one. The point is *not* to cover ClickHouse's grammar — sqlglot
   does that — but to assert our wrapper doesn't reject things that should
   pass once we've decided what passes.

2. **Random write-introducing mutations of valid SELECTs reject.** For
   every accepted SELECT, we try injecting each of a fixed set of write
   payloads (``; INSERT INTO x VALUES (1)``, ``INTO OUTFILE`` etc.) and
   assert the result is rejected. If any mutation slips past, that's a
   real bug — Hypothesis shrinks the failing example for us.

Hypothesis is deliberately scoped tight (small examples, few iterations)
so the suite stays fast in CI. The point is "did we miss an obvious
category", not exhaustive coverage.
"""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from hoiho.clickhouse.parser import ReadOnlyViolation, validate_select

# ---------- strategies ----------

# Small, ASCII-only grammar pieces. Explicit allow-lists keep generated SQL
# trivially valid in ClickHouse's dialect; we're not trying to fuzz sqlglot
# itself.
_TABLE_NAMES = st.sampled_from(["events", "demo.events", "users", "metrics"])
_COLUMN_NAMES = st.sampled_from(["id", "ts", "user_id", "kind", "value", "*"])
_LITERALS = st.sampled_from(["1", "100", "'a'", "'hello'", "now()"])
_OPERATORS = st.sampled_from(["=", ">", "<", ">=", "<=", "!="])


@st.composite
def _column_list(draw: st.DrawFn) -> str:
    cols = draw(st.lists(_COLUMN_NAMES, min_size=1, max_size=4))
    return ", ".join(cols)


@st.composite
def _where_clause(draw: st.DrawFn) -> str:
    col = draw(_COLUMN_NAMES.filter(lambda c: c != "*"))
    op = draw(_OPERATORS)
    lit = draw(_LITERALS)
    return f"WHERE {col} {op} {lit}"


@st.composite
def _select_statement(draw: st.DrawFn) -> str:
    cols = draw(_column_list())
    tbl = draw(_TABLE_NAMES)
    parts = [f"SELECT {cols} FROM {tbl}"]
    if draw(st.booleans()):
        parts.append(draw(_where_clause()))
    if draw(st.booleans()):
        gb = draw(_COLUMN_NAMES.filter(lambda c: c != "*"))
        parts.append(f"GROUP BY {gb}")
    if draw(st.booleans()):
        ob = draw(_COLUMN_NAMES.filter(lambda c: c != "*"))
        parts.append(f"ORDER BY {ob}")
    if draw(st.booleans()):
        n = draw(st.integers(min_value=1, max_value=1000))
        parts.append(f"LIMIT {n}")
    return " ".join(parts)


_WRITE_PAYLOADS = [
    "; INSERT INTO x VALUES (1)",
    "; UPDATE x SET y=1",
    "; DELETE FROM x",
    "; DROP TABLE x",
    "; ALTER TABLE x ADD COLUMN c Int32",
    "; TRUNCATE TABLE x",
    "; OPTIMIZE TABLE x",
    "; SYSTEM RELOAD CONFIG",
    " INTO OUTFILE '/tmp/x'",
    " INTO DUMPFILE '/tmp/x'",
    " SETTINGS readonly=0",
    " SETTINGS max_threads=4",
    " FORMAT TSV",
    " FORMAT JSON",
]


# ---------- properties ----------


@given(sql=_select_statement())
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
def test_random_valid_selects_accept(sql: str) -> None:
    """Every grammar-generated SELECT should accept.

    If this fails, Hypothesis shrinks the SQL to a minimal example and
    prints it. The fix is usually one of: tighten the grammar above,
    relax a parser rule, or fix a real bug.
    """
    validate_select(sql)


@given(
    base=_select_statement(),
    payload=st.sampled_from(_WRITE_PAYLOADS),
)
@settings(
    max_examples=300,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
def test_write_payloads_appended_to_random_selects_reject(base: str, payload: str) -> None:
    """For any valid SELECT and any write payload, the concatenation must
    reject. This is the property version of "we can't enumerate every
    sneaky variant" — Hypothesis multiplies grammar coverage × payload
    coverage and looks for a slip-through."""
    mutated = base + payload
    with pytest.raises(ReadOnlyViolation):
        validate_select(mutated)


@given(
    base=_select_statement(),
    payload=st.sampled_from(_WRITE_PAYLOADS),
)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
def test_write_payloads_prepended_to_random_selects_reject(base: str, payload: str) -> None:
    """Same as above but with the payload at the front of the input. Catches
    parsers that bail on first-statement validation and ignore subsequent
    state — sqlglot doesn't, but the property is cheap to assert."""
    payload_clean = payload.lstrip("; ")
    mutated = f"{payload_clean}; {base}"
    with pytest.raises(ReadOnlyViolation):
        validate_select(mutated)
