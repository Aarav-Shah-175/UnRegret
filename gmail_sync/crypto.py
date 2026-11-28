"""Fernet encryption helpers for storing Gmail OAuth refresh tokens safely at rest."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class TokenCryptoError(RuntimeError):
    """Raised when FERNET_KEY is missing/invalid or ciphertext fails verification."""


def _get_fernet() -> Fernet:
    raw_key = str(getattr(settings, "FERNET_KEY", "") or "").strip()
    if not raw_key:
        raise TokenCryptoError(
            "FERNET_KEY must be configured in .env before encrypting Gmail refresh tokens."
        )
    try:
        return Fernet(raw_key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise TokenCryptoError("Configured FERNET_KEY is not a valid Fernet key.") from exc


def encrypt_refresh_token(refresh_token: str) -> bytes:
    """Encrypt a Google OAuth refresh token for BinaryField storage."""
    if not refresh_token or not refresh_token.strip():
        raise TokenCryptoError("Cannot encrypt an empty refresh token.")
    return _get_fernet().encrypt(refresh_token.strip().encode("utf-8"))


def decrypt_refresh_token(ciphertext: bytes | memoryview) -> str:
    """Decrypt a stored Fernet-encrypted Gmail refresh token."""
    raw_bytes = bytes(ciphertext)
    if not raw_bytes:
        raise TokenCryptoError("No stored refresh token found.")
    try:
        return _get_fernet().decrypt(raw_bytes).decode("utf-8")
    except InvalidToken as exc:
        raise TokenCryptoError("Stored Gmail refresh token could not be decrypted.") from exc
