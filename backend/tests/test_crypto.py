"""Tests for ``hoiho.crypto`` — the Fernet wrapper for cluster credentials.

Four scenarios called out explicitly in the slice-3 brief:

1. ``test_encrypt_decrypt_roundtrip`` — a valid key encrypts and decrypts.
2. ``test_key_mismatch_raises_crypto_error`` — a token encrypted with key A
   does NOT decrypt under key B; failure is loud (raises) not silent.
3. ``test_init_refuses_missing_key`` / ``test_init_refuses_malformed_key``
   — ``init_cipher()`` raises on an empty or malformed env var, so the
   FastAPI lifespan fails to come up on a misconfigured deployment.
4. ``test_crypto_module_never_logs_plaintext_or_key`` — neither plaintext
   nor the key appear in any captured log record produced while the crypto
   module executes.

Plus a tamper-evidence pin on the ciphertext (it must not echo plaintext)
and a pin that error messages never leak key/token material.
"""

from __future__ import annotations

import logging

import pytest
from cryptography.fernet import Fernet

from hoiho import crypto as crypto_mod
from hoiho.crypto import CryptoError, _cipher, decrypt, encrypt, init_cipher


@pytest.fixture(autouse=True)
def _reset_cipher_cache():
    """Isolate tests from each other: each starts with no cached cipher."""
    _cipher.cache_clear()
    yield
    _cipher.cache_clear()


class _StubSettings:
    """Minimum surface ``crypto.py`` reads from Settings. Avoids the full
    pydantic validation path (which requires six other env vars to be set)."""

    def __init__(self, db_encryption_key: str) -> None:
        self.db_encryption_key = db_encryption_key


def _patch_key(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Route ``crypto.get_settings`` through a stub with the supplied key."""
    monkeypatch.setattr(
        crypto_mod, "get_settings", lambda: _StubSettings(db_encryption_key=key)
    )


def test_encrypt_decrypt_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    key = Fernet.generate_key().decode("ascii")
    _patch_key(monkeypatch, key)

    plaintext = "cluster-ro-password-42"
    token = encrypt(plaintext)
    assert decrypt(token) == plaintext

    # Tamper-evidence pin: the token must not echo the plaintext verbatim.
    # Fernet tokens are base64-wrapped ciphertext + HMAC; a bug that
    # accidentally concatenates plaintext would fail this.
    assert plaintext not in token
    # Fernet tokens start with the version byte 0x80 = `gAAAA...` in base64.
    assert token.startswith("gAAAA")


def test_key_mismatch_raises_crypto_error(monkeypatch: pytest.MonkeyPatch) -> None:
    key_a = Fernet.generate_key().decode("ascii")
    key_b = Fernet.generate_key().decode("ascii")

    _patch_key(monkeypatch, key_a)
    token = encrypt("secret")

    _cipher.cache_clear()
    _patch_key(monkeypatch, key_b)
    with pytest.raises(CryptoError, match="bad token or key mismatch"):
        decrypt(token)


def test_init_refuses_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_key(monkeypatch, "")
    with pytest.raises(CryptoError, match="HOIHO_DB_ENCRYPTION_KEY"):
        init_cipher()


def test_init_refuses_malformed_key(monkeypatch: pytest.MonkeyPatch) -> None:
    # Not valid urlsafe-base64, not 32 bytes after decode — exactly the shape
    # of the placeholder currently in ``.env.example``.
    _patch_key(monkeypatch, "replace-me-with-Fernet.generate_key-output")
    with pytest.raises(CryptoError, match="HOIHO_DB_ENCRYPTION_KEY"):
        init_cipher()


def test_crypto_module_never_logs_plaintext_or_key(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Neither plaintext nor the key may appear in any log record generated
    while encrypt/decrypt execute.

    The primary guarantee is structural: ``hoiho.crypto`` has no logger of
    its own. This test encodes that invariant — if a future edit adds a
    ``log.debug(plaintext)`` line, it fails here.
    """
    key = Fernet.generate_key().decode("ascii")
    _patch_key(monkeypatch, key)

    plaintext = "ultra-secret-password-never-log-me"
    with caplog.at_level(logging.DEBUG):
        token = encrypt(plaintext)
        roundtrip = decrypt(token)

    assert roundtrip == plaintext

    # Zero log records from ``hoiho.crypto`` itself.
    crypto_records = [r for r in caplog.records if r.name.startswith("hoiho.crypto")]
    assert crypto_records == [], f"hoiho.crypto emitted log records: {crypto_records}"

    # Belt-and-suspenders: no record at any level from any logger leaks the
    # plaintext or key.
    for record in caplog.records:
        message = record.getMessage()
        assert plaintext not in message, (
            f"plaintext leaked via {record.name}: {message!r}"
        )
        assert key not in message, f"key leaked via {record.name}: {message!r}"


def test_error_messages_never_leak_key_or_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """The string form of ``CryptoError`` must not include key or token bytes."""
    key_a = Fernet.generate_key().decode("ascii")
    key_b = Fernet.generate_key().decode("ascii")

    _patch_key(monkeypatch, key_a)
    token = encrypt("secret-plaintext")

    _cipher.cache_clear()
    _patch_key(monkeypatch, key_b)
    with pytest.raises(CryptoError) as excinfo:
        decrypt(token)

    message = str(excinfo.value)
    assert token not in message
    assert key_a not in message
    assert key_b not in message
    assert "secret-plaintext" not in message
