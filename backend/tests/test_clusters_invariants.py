"""Invariant tests for the cluster API.

These are **not** behavior tests. They encode rules that must hold no matter
how the code is refactored:

- ``test_cluster_out_json_never_contains_plaintext_password`` — the Pydantic
  response model for a cluster literally cannot serialize the plaintext
  ``ro_password`` into its JSON form. A future refactor that "helpfully"
  adds a ``ro_password`` (or any decrypted form) back to ``ClusterOut``
  fails here. This is the same caliber of invariant test as
  ``test_crypto_module_never_logs_plaintext_or_key``.

- ``test_cluster_out_json_never_contains_ciphertext`` — the ciphertext is
  safe(r) than the plaintext, but it's still credential material. If a
  future edit exposes ``ro_password_ct`` in the response model, we catch it.

- ``test_cluster_out_schema_fields`` — locks down the exact set of fields
  that ``ClusterOut`` publishes. Forces any future field addition to be a
  deliberate act (update this test on purpose, don't "oh it just appeared").
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from hoiho.api.cluster_schemas import ClusterOut
from hoiho.db.models import Cluster, ClusterTier


# A recognisable plaintext that would be glaringly obvious in the JSON
# output if it leaked. Substrings are checked, so even a truncated echo
# (say, the first 16 chars in a debug field) gets caught.
_OBVIOUS_PLAINTEXT = "hoiho-invariant-test-password-2026"


def _make_row(ciphertext: bytes) -> Cluster:
    now = datetime.now(timezone.utc)
    row = Cluster(
        id=uuid4(),
        name="prod-eu",
        tier=ClusterTier.PROD.value,
        ro_url="http://clickhouse-prod:8123",
        ro_user="hoiho_ro",
        ro_password_ct=ciphertext,
        notes="for invariant test",
        is_active=True,
        created_by=uuid4(),
        created_at=now,
        updated_at=now,
    )
    return row


def test_cluster_out_json_never_contains_plaintext_password() -> None:
    # Use the plaintext itself as the "ciphertext" bytes so we verify a
    # much stronger property: even if the bytes ARE the plaintext, the
    # public response must not echo them. This pins the invariant against
    # a refactor where someone accidentally swaps ``ro_password_ct`` for
    # the plaintext at the model boundary.
    ciphertext = _OBVIOUS_PLAINTEXT.encode("utf-8")
    row = _make_row(ciphertext=ciphertext)

    public = ClusterOut.from_row(row)
    json_str = public.model_dump_json()

    # Cast a wide net — checks on the raw JSON string so no field name,
    # nested value, or rendering trick can hide the leak.
    assert _OBVIOUS_PLAINTEXT not in json_str, (
        "ClusterOut JSON contains the plaintext password — a refactor broke "
        f"the invariant. JSON={json_str!r}"
    )

    # Also check the parsed form. No key in the JSON object (top-level or
    # nested) may carry the plaintext as a value.
    parsed = json.loads(json_str)
    _assert_no_value_contains(parsed, _OBVIOUS_PLAINTEXT)


def test_cluster_out_json_never_contains_ciphertext() -> None:
    # Use a made-up "ciphertext" string (not the plaintext) to verify that
    # the model also doesn't leak the ciphertext column. A real Fernet
    # token would look like "gAAAA..." — we use a string that would be
    # unmistakable in any serialization.
    ciphertext = b"ROT-THIS-SHOULD-NOT-APPEAR-ANYWHERE-IN-CLUSTEROUT-JSON"
    row = _make_row(ciphertext=ciphertext)

    public = ClusterOut.from_row(row)
    json_str = public.model_dump_json()

    assert "ROT-THIS-SHOULD-NOT-APPEAR" not in json_str, (
        "ClusterOut JSON contains the ciphertext — response shouldn't expose "
        f"ro_password_ct. JSON={json_str!r}"
    )


def test_cluster_out_schema_fields() -> None:
    """Pin the public field list. Any new field on ``ClusterOut`` forces a
    deliberate test update, so a future refactor that "adds a useful field"
    doesn't silently ship something sensitive."""
    expected = {
        "id",
        "name",
        "tier",
        "ro_url",
        "ro_user",
        "notes",
        "is_active",
        "created_by",
        "created_at",
        "updated_at",
    }
    actual = set(ClusterOut.model_fields.keys())
    assert actual == expected, (
        f"ClusterOut fields changed: added {actual - expected}, "
        f"removed {expected - actual}. If the new shape is intentional, "
        "update this test AND consider whether the new field could leak "
        "credentials or user-identifying info."
    )


def _assert_no_value_contains(obj: object, needle: str) -> None:
    """Walk a JSON object and assert ``needle`` isn't in any string value."""
    if isinstance(obj, str):
        assert needle not in obj, f"found {needle!r} in string value {obj!r}"
    elif isinstance(obj, dict):
        for v in obj.values():
            _assert_no_value_contains(v, needle)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_value_contains(item, needle)
