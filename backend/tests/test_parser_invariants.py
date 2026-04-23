"""Invariant tests for hoiho.clickhouse.parser.

Same caliber as the crypto module's "never logs plaintext" and the cluster
model's "never serializes ro_password" tests: these encode rules that must
hold regardless of future refactors.

The headline invariant — **exactly one acceptance path** — is verified
structurally. If a future edit introduces an early ``return`` or ``return
None`` inside ``validate_select``, this test fails; you cannot accidentally
short-circuit acceptance past a later check without a PR review noticing.
"""

from __future__ import annotations

import ast
import inspect

from hoiho.clickhouse import parser as parser_mod


def _get_function_ast(fn: object) -> ast.FunctionDef:
    """Return the ``ast.FunctionDef`` for ``fn`` using ``inspect.getsource``."""
    src = inspect.getsource(fn)  # type: ignore[arg-type]
    module = ast.parse(src)
    # ``inspect.getsource`` returns just the function source, so there's
    # exactly one top-level node.
    node = module.body[0]
    assert isinstance(node, ast.FunctionDef), f"expected FunctionDef, got {type(node)}"
    return node


def test_validate_select_has_zero_return_statements() -> None:
    """No explicit ``return`` inside ``validate_select``.

    This is the "exactly one acceptance path" invariant. The function ends
    with an implicit ``return None``; any path through the body either
    raises ``ReadOnlyViolation`` (rejection) or falls through to that
    implicit end-of-function (acceptance). If a future edit adds ``return``
    — conditional or unconditional — it can smuggle in a second acceptance
    path, bypassing later checks. That's what this test catches.
    """
    fn_ast = _get_function_ast(parser_mod.validate_select)
    returns = [n for n in ast.walk(fn_ast) if isinstance(n, ast.Return)]
    assert returns == [], (
        f"validate_select has {len(returns)} explicit return statement(s); "
        f"expected 0 — the only acceptance path is the implicit end-of-function. "
        f"If you need early-exit logic, raise ReadOnlyViolation for rejections "
        f"or restructure the remaining checks to still run."
    )


def test_validate_identifier_has_zero_return_statements() -> None:
    """Same invariant on the identifier validator."""
    fn_ast = _get_function_ast(parser_mod.validate_identifier)
    returns = [n for n in ast.walk(fn_ast) if isinstance(n, ast.Return)]
    assert returns == [], (
        f"validate_identifier has {len(returns)} explicit return(s); expected 0."
    )


def test_parser_module_has_no_logger() -> None:
    """Parser is log-free — same property as ``hoiho.crypto``.

    Rationale: this module sees the full user-submitted SQL string. Even
    ``log.debug(sql)`` would put potentially-sensitive query text into
    whatever log handler is configured, and debug-level enablement in
    production is a known attacker ask. Structural guarantee via inspection
    of module imports + absence of ``logging`` references.
    """
    src = inspect.getsource(parser_mod)
    assert "import logging" not in src, (
        "parser module imports logging — SQL strings must never touch a logger"
    )
    assert "logger = " not in src and "log = " not in src, (
        "parser module creates a logger — do not log SQL in this module"
    )


def test_readonly_violation_message_never_echoes_sql() -> None:
    """Check the rejection messages by eyeballing: the exceptions should
    name the failing rule, not the offending SQL fragment.

    We exercise a handful of cases and assert no overlap between the input
    and the message. Complementary to the structural check — a regression
    that starts embedding the SQL in the message (for "helpful errors")
    trips this.
    """
    from hoiho.clickhouse.parser import ReadOnlyViolation, validate_select

    # All probes are deliberately rejection-eligible — the property under
    # test is "the rejection message doesn't echo SQL", not "SELECTs get
    # rejected".
    injection_probes = [
        ("SELECT 1; DROP TABLE events_secret", "events_secret"),
        ("INSERT INTO super_secret VALUES (1)", "super_secret"),
        ("SYSTEM KILL 'leak-me'", "leak-me"),
        ("SELECT 1 INTO OUTFILE '/etc/passwd-leak'", "passwd-leak"),
        ("SELECT 1 SETTINGS readonly=0 -- secret_var", "secret_var"),
    ]
    for sql, needle in injection_probes:
        try:
            validate_select(sql)
        except ReadOnlyViolation as exc:
            message = str(exc)
            assert needle not in message, (
                f"rejection message leaked SQL fragment {needle!r}: {message!r}"
            )
        else:
            raise AssertionError(f"expected rejection for {sql!r}")
