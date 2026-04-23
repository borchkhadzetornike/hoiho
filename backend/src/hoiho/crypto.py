"""Symmetric encryption for sensitive credentials at rest.

Cluster credentials — specifically the per-cluster ``ro_password`` — are
stored encrypted in Postgres. The key comes from ``HOIHO_DB_ENCRYPTION_KEY``
(see ``hoiho.config``). This module is intentionally small and log-free:
plaintext and key material never touch a logger here, so a misconfiguration
elsewhere in the logging pipeline can't exfiltrate credentials via this
path.

Startup contract
----------------
``init_cipher()`` is called from the FastAPI lifespan (``hoiho.main``). If
the env var is missing or malformed, startup fails. Rationale: we'd rather
a crashed container than a container that boots "healthy" and then 500s on
the first cluster-CRUD request — that failure mode is harder to diagnose
and much easier to miss.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from hoiho.config import get_settings


class CryptoError(Exception):
    """Raised on any symmetric-encryption failure."""


_KEY_HELP = (
    "HOIHO_DB_ENCRYPTION_KEY is missing or not a valid Fernet key "
    "(32 bytes urlsafe-base64). Generate one with: "
    "python -c 'from cryptography.fernet import Fernet; "
    "print(Fernet.generate_key().decode())'"
)


@lru_cache(maxsize=1)
def _cipher() -> Fernet:
    """Build the process-wide Fernet once, from the configured key."""
    key = get_settings().db_encryption_key or ""
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        # Intentionally terse — no key material in the message.
        raise CryptoError(_KEY_HELP) from exc


def init_cipher() -> None:
    """Warm the cipher cache at startup. Raises :class:`CryptoError` on bad key.

    Call from ``hoiho.main``'s lifespan so a misconfigured deployment fails
    to come up, not at the first encrypt/decrypt call.
    """
    _cipher()


def encrypt(plaintext: str) -> str:
    """Encrypt a string; returns a urlsafe-base64 ASCII token."""
    return _cipher().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    """Decrypt a Fernet token. Raises :class:`CryptoError` on any failure.

    We translate ``InvalidToken`` to a terse ``CryptoError`` so callers
    don't import a crypto-library type just to handle "bad ciphertext" and
    so the error message never echoes the ciphertext or key.
    """
    try:
        return _cipher().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("decrypt failed: bad token or key mismatch") from exc
