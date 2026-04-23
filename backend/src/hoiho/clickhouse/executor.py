"""Read-only query execution against a registered ClickHouse cluster.

This module is the consumer side of the parser. Every query that hoiho
dispatches to a cluster goes through ``execute_query`` — there is no
"unsafe path" that bypasses ``validate_select``. The executor is also the
single owner of the ``readonly=2`` + ``max_execution_time`` settings on
the clickhouse-connect client, so layer 1 (parser) and layer 2 (grants +
session settings) are both applied uniformly.

Result shape
------------
:class:`QueryResult` is the JSON-friendly payload the API returns and the
frontend renders. It carries column metadata, the rows themselves,
execution stats, and a ``truncated`` flag set when we capped the row
count for safety. ``row_cap`` is a soft limit (10 000 rows) — anything
larger is fine on the cluster, we just don't ship it to the browser as
one big blob.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import clickhouse_connect
from clickhouse_connect.driver.exceptions import ClickHouseError

from hoiho.clickhouse.parser import validate_select
from hoiho.crypto import CryptoError, decrypt
from hoiho.db.models import Cluster

# Soft cap on rows shipped to the browser. Beyond this we set ``truncated=True``
# and slice. Keeps the JSON payload bounded and the React tree manageable.
DEFAULT_ROW_CAP = 10_000


class ExecutionError(Exception):
    """Raised on any failure that isn't a parser rejection.

    Distinct from :class:`ReadOnlyViolation` so handlers can map them to
    different HTTP status codes (parser → 400, execution → 502/504/500).
    """


@dataclass(frozen=True, slots=True)
class ColumnMeta:
    name: str
    type: str


@dataclass(frozen=True, slots=True)
class QueryResult:
    columns: list[ColumnMeta]
    rows: list[list[Any]]
    row_count: int
    duration_ms: int
    query_id: str
    truncated: bool


async def execute_query(
    cluster: Cluster,
    sql: str,
    *,
    query_id: UUID,
    timeout_secs: float = 30.0,
    row_cap: int = DEFAULT_ROW_CAP,
) -> QueryResult:
    """Validate, dispatch, and shape a read-only query.

    Order of operations is load-bearing:

    1. ``validate_select`` runs first. Bad SQL never reaches the cluster.
    2. Cluster credentials are decrypted *after* validation passes — we
       don't want to invoke the Fernet path on input we'll reject anyway.
    3. The clickhouse-connect client is configured with ``readonly=2`` and
       ``max_execution_time`` from this call's ``timeout_secs``. Layer 2
       of the safety guarantee — the cluster itself refuses writes even if
       layer 1 ever lets one slip.

    Raises:
        ReadOnlyViolation: the parser rejected the input. Surface as HTTP
            400 with the validator's message.
        ExecutionError: the cluster, network, or decrypt path failed.
            Wrap the underlying error for diagnostics; do not echo the SQL.
    """
    # Layer 1.
    validate_select(sql)

    # Layer 2 client (decrypts + opens with readonly=2 + timeouts).
    client = await open_readonly_client(cluster, timeout_secs=timeout_secs)

    started = perf_counter()
    try:
        # query_id is a per-query SETTING for clickhouse-connect, not a
        # top-level kwarg. Audit log keys on this id; system.query_log on
        # the cluster echoes it back so post-hoc cost/perf analysis joins.
        result = await client.query(sql, settings={"query_id": str(query_id)})
    except ClickHouseError as exc:
        raise ExecutionError(_scrub(str(exc))) from None
    except Exception as exc:  # noqa: BLE001
        raise ExecutionError(
            f"query failed: {type(exc).__name__}: {_scrub(str(exc))}"
        ) from None
    finally:
        await safe_close(client)

    duration_ms = int((perf_counter() - started) * 1000)

    # Build column metadata + bounded row slice. clickhouse-connect's
    # QueryResult exposes column_names + column_types as parallel lists;
    # ``result_rows`` is a list-of-lists.
    column_names: list[str] = list(getattr(result, "column_names", []) or [])
    column_types_raw = list(getattr(result, "column_types", []) or [])
    # ClickHouseType objects expose ``.name`` (e.g. "UInt8", "String",
    # "Nullable(Int64)"). ``str()`` on them is the default object repr,
    # which is useless for display.
    columns = [
        ColumnMeta(
            name=n,
            type=getattr(t, "name", None) or str(t),
        )
        for n, t in zip(column_names, column_types_raw, strict=False)
    ]

    raw_rows: list[list[Any]] = [list(r) for r in (result.result_rows or [])]
    truncated = len(raw_rows) > row_cap
    rows = raw_rows[:row_cap] if truncated else raw_rows

    return QueryResult(
        columns=columns,
        rows=_jsonify_rows(rows),
        row_count=len(rows),
        duration_ms=duration_ms,
        query_id=str(query_id),
        truncated=truncated,
    )


# ---------- shared client helpers ----------


async def open_readonly_client(
    cluster: Cluster, *, timeout_secs: float
) -> Any:
    """Decrypt the cluster password and open a read-only async clickhouse-connect
    client.

    Used by :func:`execute_query` for user SQL and by the slice-6 schema
    endpoints for ``system.*`` metadata reads. Same ``readonly=2`` + bounded
    ``max_execution_time`` settings in both places — the single choke-point
    for "layer 2" (cluster-side read-only enforcement) lives here.

    Raises :class:`ExecutionError` on any failure. Caller is responsible for
    closing via :func:`safe_close`.
    """
    try:
        ro_password = decrypt(cluster.ro_password_ct.decode("ascii"))
    except CryptoError as exc:
        raise ExecutionError(str(exc)) from None

    host, port, scheme = _split_url(cluster.ro_url)

    try:
        return await clickhouse_connect.get_async_client(
            interface=scheme,
            host=host,
            port=port,
            username=cluster.ro_user,
            password=ro_password,
            connect_timeout=timeout_secs,
            send_receive_timeout=timeout_secs,
            settings={
                # Layer 2 belt: the user has SELECT-only grants, but
                # readonly=2 also forbids settings that could re-enable
                # writes. Defence in depth.
                "readonly": 2,
                "max_execution_time": int(timeout_secs),
            },
        )
    except ClickHouseError as exc:
        raise ExecutionError(_scrub(str(exc))) from None
    except Exception as exc:  # noqa: BLE001
        raise ExecutionError(
            f"client setup failed: {type(exc).__name__}: {_scrub(str(exc))}"
        ) from None


async def safe_close(client: Any) -> None:
    """Close a client without raising — a failure during close doesn't tell
    the caller anything they need to act on."""
    try:
        await client.close()
    except Exception:
        pass


# ---------- helpers ----------


def _split_url(ro_url: str) -> tuple[str, int, str]:
    """Same shape as ``probe._split_url`` — duplicated for module independence.

    Both this and the probe live under ``hoiho.clickhouse``; if a third caller
    appears we'll factor a single helper. For now the duplication is one
    function, easier to audit than a shared helper layer.
    """
    parsed = urlparse(ro_url)
    scheme = (parsed.scheme or "http").lower()
    if scheme not in ("http", "https"):
        raise ExecutionError(
            f"unsupported cluster URL scheme {scheme!r}; expected http or https"
        )
    host = parsed.hostname
    if not host:
        raise ExecutionError(f"cluster URL has no host component: {ro_url!r}")
    port = parsed.port or (8443 if scheme == "https" else 8123)
    return host, port, scheme


def _jsonify_rows(rows: list[list[Any]]) -> list[list[Any]]:
    """Convert non-JSON-native types (datetimes, UUIDs, Decimals, bytes) to
    strings. clickhouse-connect already handles most natives, but a few
    column types come back as Python objects that ``json.dumps`` chokes on.
    """
    out: list[list[Any]] = []
    for row in rows:
        out.append([_jsonify_cell(v) for v in row])
    return out


def _jsonify_cell(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str, list, dict)):
        return value
    # datetime, date, UUID, Decimal, IPv4/IPv6, bytes — str() is fine for v1.
    # ClickHouse columns we'd expect to need this: DateTime, Date, UUID,
    # Decimal, IPv4, IPv6, FixedString.
    if isinstance(value, (bytes, bytearray)):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return value.hex()
    return str(value)


def _scrub(message: str) -> str:
    """Bound and flatten an error string before it reaches the API response.

    Don't let a multi-page driver traceback become the response body, and
    don't echo the SQL — the parser-rejection messages already follow this
    rule (see ``parser.ReadOnlyViolation``).
    """
    return " ".join(message.split())[:300]
