"""Argon2id password hashing via argon2-cffi.

Default parameters until we have evidence to tune them (see ADR-0002). The
``argon2_cffi.PasswordHasher`` class encodes the parameters into the hash
itself — we can change defaults later and old hashes will transparently
re-hash on next successful login via ``needs_rehash``.
"""

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError

_hasher = PasswordHasher()


def hash_password(plain: str) -> str:
    """Return the argon2 hash for a plaintext password."""
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True iff ``plain`` matches ``hashed``. Does not raise on mismatch."""
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    """True if the stored hash uses older-than-default parameters. Callers should
    re-hash on next successful login to upgrade the stored representation."""
    return _hasher.check_needs_rehash(hashed)
