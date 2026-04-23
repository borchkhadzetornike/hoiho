"""Integration tests for the three-check connection probe.

These tests require a live ClickHouse server with the ``hoiho_ro`` and
``hoiho_rw`` users described in ``docker/clickhouse-init/init.sql``:

    hoiho_ro: GRANT SELECT ON *.*
    hoiho_rw: GRANT SELECT ON *.*  +  GRANT INSERT ON default.*

The tests are skipped when ``HOIHO_TEST_CH_URL`` isn't set. CI sets it from
the docker-compose ClickHouse; developers can export it locally with::

    export HOIHO_TEST_CH_URL=http://localhost:8123

The key assertion — and the whole reason this test exists — is that
``hoiho_rw`` fails check #3 with ``INSERT`` named in the error message.
That's the CLAUDE.md "Safety rule, two layers" guarantee in action: even
if an operator pastes a write-capable credential into the cluster form, the
probe refuses to register it before a query is ever sent.
"""

from __future__ import annotations

import os

import pytest

from hoiho.clickhouse.probe import run_probe


_CH_URL = os.environ.get("HOIHO_TEST_CH_URL")

skip_without_ch = pytest.mark.skipif(
    _CH_URL is None,
    reason="Set HOIHO_TEST_CH_URL to a live ClickHouse (docker compose up clickhouse).",
)


@skip_without_ch
async def test_hoiho_ro_passes_all_three_checks() -> None:
    """Read-only user: TCP / auth / grants — all green."""
    assert _CH_URL is not None  # for mypy
    probe = await run_probe(
        ro_url=_CH_URL,
        ro_user="hoiho_ro",
        ro_password="hoiho_ro_password",
        timeout_secs=5.0,
    )

    assert probe.tcp.ok, probe.tcp.detail
    assert probe.auth.ok, probe.auth.detail
    assert probe.grants.ok, probe.grants.detail
    assert probe.ok


@skip_without_ch
async def test_hoiho_rw_fails_check_3_with_insert_named() -> None:
    """Write-capable user: TCP + auth pass; grants FAIL with INSERT named.

    This is the backstop against an operator pasting a write-capable
    credential into ``POST /clusters``. The probe rejects before persisting
    the credential for any subsequent use.
    """
    assert _CH_URL is not None  # for mypy
    probe = await run_probe(
        ro_url=_CH_URL,
        ro_user="hoiho_rw",
        ro_password="hoiho_rw_password",
        timeout_secs=5.0,
    )

    # Checks 1 and 2 pass — server is reachable and creds authenticate.
    assert probe.tcp.ok, probe.tcp.detail
    assert probe.auth.ok, probe.auth.detail

    # Check 3 fails loudly with the specific write verb named.
    assert not probe.grants.ok, (
        f"grants check unexpectedly passed for hoiho_rw: {probe.grants.detail}"
    )
    assert "INSERT" in probe.grants.detail, (
        f"grants error doesn't name the INSERT grant: {probe.grants.detail}"
    )
    assert probe.ok is False


@skip_without_ch
async def test_wrong_password_fails_check_2_and_skips_3() -> None:
    """Bad password: TCP passes, auth fails, grants skipped."""
    assert _CH_URL is not None  # for mypy
    probe = await run_probe(
        ro_url=_CH_URL,
        ro_user="hoiho_ro",
        ro_password="definitely-not-the-password",
        timeout_secs=5.0,
    )

    assert probe.tcp.ok
    assert not probe.auth.ok
    assert not probe.grants.ok
    assert "Skipped" in probe.grants.detail


async def test_unreachable_host_fails_check_1_and_skips_2_and_3() -> None:
    """Bad host: TCP fails, auth + grants both skipped. No live CH needed."""
    probe = await run_probe(
        ro_url="http://127.0.0.1:1",  # almost-certainly nothing listening
        ro_user="hoiho_ro",
        ro_password="whatever",
        timeout_secs=2.0,
    )

    assert not probe.tcp.ok
    assert not probe.auth.ok
    assert not probe.grants.ok
    assert "Skipped" in probe.auth.detail
    assert "Skipped" in probe.grants.detail
