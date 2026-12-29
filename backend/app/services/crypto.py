"""Token encryption, hashing, and opaque secret generation helpers."""

from __future__ import annotations

import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken


def _derive_fernet_key(secret: str) -> bytes:
    """Accept a valid 44-char Fernet key or derive one deterministically via SHA-256."""
    raw = secret.strip().encode("utf-8")
    try:
        Fernet(raw)
        return raw
    except (ValueError, TypeError):
        return base64.urlsafe_b64encode(hashlib.sha256(raw).digest())


class TokenCipher:
    """Symmetric Fernet cipher for encrypting GitHub OAuth tokens at rest."""

    def __init__(self, secret: str) -> None:
        if not secret or not secret.strip():
            raise ValueError("TokenCipher requires a non-empty secret key.")
        self._fernet = Fernet(_derive_fernet_key(secret))

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Failed to decrypt stored token.") from exc


def hash_token(token: str) -> str:
    """Return hex SHA-256 digest so raw session/state tokens are never stored in DB."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)
