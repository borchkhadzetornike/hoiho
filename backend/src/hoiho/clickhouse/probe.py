"""Three-check connection probe for a registered ClickHouse cluster.

The probe is the second of hoiho's two-layer safety mechanism for the
read-only guarantee (the first is the ``sqlglot``-based SELECT parser
landing in slice 5): if an operator accidentally pastes a read-write
credential into a cluster row, the probe rejects it at *save* time, before
the credential is used to serve queries. See ``CLAUDE.md`` § "Safety rule".

Checks
------
1. **TCP reachable** — can we open a socket to host:port at all?
2. **Auth** — does ``SELECT 1`` succeed with the supplied user/password?
3. **Grants** — does ``SHOW GRANTS`` contain any write verb
   (``INSERT``/``ALTER``/``CREATE``/``DROP``/etc.)? If yes, reject with the
   specific verbs named — the operator's next step is to fix grants on the
   cluster, not in hoiho.

Timeouts are short (see ``fleet_cluster_timeout_secs``). The caller is a
HTTP handler; we'd rather fail fast with an explanatory error than hang.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import clickhouse_connect
from clickhouse_connect.driver.exceptions import ClickHouseError

# Write-oriented ClickHouse access types. Any of these on the read user is a
# hard failure. Derived from CLAUDE.md § non-goals + ClickHouse's grammar
# (https://clickhouse.com/docs/en/sql-reference/statements/grant).
_WRITE_GRANTS = frozenset(
    {
        "INSERT",
        "ALTER",
        "CREATE",
        "DROP",
        "UPDATE",
        "DELETE",
        "TRUNCATE",
        "RENAME",
        "ATTACH",
        "DETACH",
        "OPTIMIZE",
        "KILL",
        "GRANT",
        "REVOKE",
        "SYSTEM",
    }
)

# Matches the verb-list between `GRANT` and `ON`, e.g. `GRANT SELECT, INSERT ON db.*`.
# The lazy `+?` stops at the first `ON` so multi-word access types (like
# `ALTER UPDATE`) are captured as part of the verbs string rather than swallowing
# the word "ON" that appears inside.
_GRANT_RE = re.compile(r"^\s*GRANT\s+(.+?)\s+ON\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class CheckResult:
    ok: bool
    detail: str


@dataclass(frozen=True, slots=True)
class ProbeResult:
    tcp: CheckResult
    auth: CheckResult
    grants: CheckResult

    @property
    def ok(self) -> bool:
        return self.tcp.ok and self.auth.ok and self.grants.ok


async def run_probe(
    *, ro_url: str, ro_user: str, ro_password: str, timeout_secs: float
) -> ProbeResult:
    """Run all three checks and return a structured result.

    The function never raises on connection/credential problems — those become
    CheckResult(ok=False, …). It *does* raise on truly unexpected failures
    (programming errors); FastAPI's exception handler turns those into a 500
    with an error_id.
    """
    host, port, scheme = _split_url(ro_url)

    tcp = await _check_tcp(host, port, timeout_secs)
    if not tcp.ok:
        # No point in auth or grants if we can't even reach the server.
        skip = CheckResult(ok=False, detail="Skipped: TCP check failed.")
        return ProbeResult(tcp=tcp, auth=skip, grants=skip)

    auth = await _check_auth(scheme, host, port, ro_user, ro_password, timeout_secs)
    if not auth.ok:
        skip = CheckResult(ok=False, detail="Skipped: auth check failed.")
        return ProbeResult(tcp=tcp, auth=auth, grants=skip)

    grants = await _check_grants(scheme, host, port, ro_user, ro_password, timeout_secs)
    return ProbeResult(tcp=tcp, auth=auth, grants=grants)


def _split_url(ro_url: str) -> tuple[str, int, str]:
    """Parse ``scheme://host[:port]`` → ``(host, port, scheme)``.

    Defaults to ClickHouse's HTTP port 8123 (``http`` / ``https``) when the
    URL omits an explicit port.
    """
    parsed = urlparse(ro_url)
    scheme = (parsed.scheme or "http").lower()
    if scheme not in ("http", "https"):
        raise ValueError(
            f"Unsupported cluster URL scheme {scheme!r}; expected http or https."
        )
    host = parsed.hostname
    if not host:
        raise ValueError(f"Cluster URL {ro_url!r} has no host component.")
    port = parsed.port or (8443 if scheme == "https" else 8123)
    return host, port, scheme


async def _check_tcp(host: str, port: int, timeout: float) -> CheckResult:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
    except (TimeoutError, asyncio.TimeoutError):
        return CheckResult(ok=False, detail=f"Timeout connecting to {host}:{port}.")
    except OSError as exc:
        return CheckResult(
            ok=False, detail=f"Cannot reach {host}:{port}: {exc.strerror or exc}."
        )
    writer.close()
    try:
        await writer.wait_closed()
    except Exception:
        # Close failure after a successful open is not interesting for the
        # reachability check — the TCP handshake already succeeded.
        pass
    return CheckResult(ok=True, detail=f"Reachable at {host}:{port}.")


async def _check_auth(
    scheme: str, host: str, port: int, user: str, password: str, timeout: float
) -> CheckResult:
    try:
        client = await clickhouse_connect.get_async_client(
            interface=scheme,
            host=host,
            port=port,
            username=user,
            password=password,
            connect_timeout=timeout,
            send_receive_timeout=timeout,
        )
    except ClickHouseError as exc:
        return CheckResult(ok=False, detail=f"Auth failed: {_scrub(str(exc))}")
    except Exception as exc:  # noqa: BLE001 — surface setup errors to the operator
        return CheckResult(
            ok=False, detail=f"Client setup failed: {type(exc).__name__}: {_scrub(str(exc))}"
        )
    try:
        result = await client.query("SELECT 1")
        rows = list(result.result_rows)
        if not rows or rows[0][0] != 1:
            return CheckResult(ok=False, detail="SELECT 1 returned unexpected result.")
        return CheckResult(ok=True, detail="Authenticated; SELECT 1 returned 1.")
    except ClickHouseError as exc:
        return CheckResult(ok=False, detail=f"Auth failed: {_scrub(str(exc))}")
    finally:
        await _safe_close(client)


async def _check_grants(
    scheme: str, host: str, port: int, user: str, password: str, timeout: float
) -> CheckResult:
    try:
        client = await clickhouse_connect.get_async_client(
            interface=scheme,
            host=host,
            port=port,
            username=user,
            password=password,
            connect_timeout=timeout,
            send_receive_timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        return CheckResult(ok=False, detail=f"Client setup failed: {_scrub(str(exc))}")
    try:
        result = await client.query("SHOW GRANTS FOR CURRENT_USER()")
        grant_lines = [str(row[0]) for row in result.result_rows]
        write_verbs = _extract_write_verbs(grant_lines)
        if write_verbs:
            verbs_list = ", ".join(sorted(write_verbs))
            return CheckResult(
                ok=False,
                detail=(
                    f"User has write grants: {verbs_list}. "
                    "Revoke write access on the cluster before registering — "
                    "hoiho refuses to use a credential that can mutate data."
                ),
            )
        if not grant_lines:
            return CheckResult(
                ok=False,
                detail="SHOW GRANTS returned no rows — user cannot read anything.",
            )
        return CheckResult(
            ok=True, detail=f"SELECT-only ({len(grant_lines)} grant row(s))."
        )
    except ClickHouseError as exc:
        return CheckResult(ok=False, detail=f"SHOW GRANTS failed: {_scrub(str(exc))}")
    finally:
        await _safe_close(client)


def _extract_write_verbs(grant_lines: list[str]) -> set[str]:
    """Return the subset of ``_WRITE_GRANTS`` that appear in the grant output."""
    found: set[str] = set()
    for line in grant_lines:
        match = _GRANT_RE.match(line)
        if not match:
            continue
        raw_verbs = match.group(1)
        for piece in raw_verbs.split(","):
            verb = piece.strip().upper().split()[0] if piece.strip() else ""
            if verb in _WRITE_GRANTS:
                found.add(verb)
    return found


def _scrub(message: str) -> str:
    """Return a bounded-length, single-line version of an error message.

    We pass these through to the API response so the operator knows what
    happened. Don't let a giant driver traceback become a response body.
    """
    flat = " ".join(message.split())
    return flat[:300]


async def _safe_close(client: Any) -> None:
    try:
        await client.close()
    except Exception:
        pass
