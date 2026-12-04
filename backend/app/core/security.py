# FILE:                  backend/app/core/security.py
# PURPOSE:               Cryptographic and authentication primitives: JWT token issue/verify, `X-Admin-API-Key` validation, one-time code hashing, and Meta webhook HMAC verification.
# FEATURES:              Web JWT auth (F26), Admin route protection, WhatsApp webhook security
# TECH:                  `python-jose` (HS256 JWT), Python `hmac`/`hashlib` (`sha256`, `compare_digest`), `secrets`.
# CONTENTS TO IMPLEMENT:
#   - `create_access_token(user_id: UUID, expires_delta: timedelta | None = None) -> str`
#   - `create_refresh_token(user_id: UUID) -> str`
#   - `decode_jwt_token(token: str) -> dict[str, Any]`
#   - `hash_otp_code(code: str) -> str` / `verify_otp_code(code: str, code_hash: str) -> bool`
#   - `verify_whatsapp_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool` (validates `X-Hub-Signature-256: sha256=...`)
#   - `verify_admin_api_key(api_key: str | None, expected_key: str) -> bool` (constant-time `hmac.compare_digest`)
# INPUTS:                `JWT_SECRET`, `ADMIN_API_KEY`, `WHATSAPP_APP_SECRET` from `Settings`; HTTP headers and raw webhook body.
# OUTPUTS:               Signed JWT strings, decoded claims, and constant-time verification booleans.
# CONNECTS TO:           app/core/config.py, app/core/dependencies.py, app/users/service.py, app/whatsapp/webhook.py, app/admin/router.py.
# DATA NOTES:            Store only hashed OTP/login/number-change codes in the database—never plaintext codes.
# GOTCHAS:               Meta `X-Hub-Signature-256` MUST be computed against the exact raw request body bytes before JSON parsing; use `hmac.compare_digest` to prevent timing attacks.
# TODO:                  1) Implement JWT access/refresh helpers 2) Implement HMAC-SHA256 webhook verifier 3) Implement constant-time admin key and OTP hash helpers.
# FILE:                  backend/app/core/security.py
# PURPOSE:               Cryptographic and authentication primitives: JWT token issue/verify, `X-Admin-API-Key` validation,
#                        one-time code hashing, and Meta webhook HMAC verification.
# FEATURES:              Web JWT auth (F26), Admin route protection, WhatsApp webhook security
# TECH:                  `python-jose` (HS256 JWT), Python `hmac`/`hashlib` (`sha256`, `compare_digest`), `secrets`.
# CONNECTS TO:           app/core/config.py, app/core/exceptions.py, app/core/dependencies.py, app/users/service.py,
#                        app/whatsapp/webhook.py, app/admin/router.py.
#
# DATA NOTES:            Store only hashed OTP/login/number-change codes in the database, never plaintext.
# GOTCHAS:               Meta's `X-Hub-Signature-256` must be computed over the exact raw request body bytes BEFORE JSON
#                        parsing. All secret comparisons use `hmac.compare_digest` on bytes (str inputs with non-ASCII
#                        characters would otherwise raise TypeError).

from __future__ import annotations

import hashlib
import hmac
import secrets
import string
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from jose import ExpiredSignatureError, JWTError, jwt

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

__all__ = [
    "ACCESS_TOKEN_TYPE",
    "REFRESH_TOKEN_TYPE",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "create_access_token",
    "create_refresh_token",
    "decode_jwt_token",
    "generate_otp_code",
    "hash_otp_code",
    "verify_otp_code",
    "verify_whatsapp_signature",
    "verify_admin_api_key",
]

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"
# Settings has no refresh-token lifetime field, so it is a module constant.
# Promote it to Settings (REFRESH_TOKEN_EXPIRE_DAYS) if you need it configurable.
REFRESH_TOKEN_EXPIRE_DAYS = 7

_WHATSAPP_SIGNATURE_PREFIX = "sha256="


# --------------------------------------------------------------------------------------
# JWT
# --------------------------------------------------------------------------------------
def _encode_token(user_id: UUID, token_type: str, expires_delta: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: UUID, expires_delta: timedelta | None = None) -> str:
    """Issue a short-lived access JWT (default lifetime: `ACCESS_TOKEN_EXPIRE_MINUTES`)."""
    settings = get_settings()
    delta = (
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        if expires_delta is None
        else expires_delta
    )
    return _encode_token(user_id, ACCESS_TOKEN_TYPE, delta)


def create_refresh_token(user_id: UUID) -> str:
    """Issue a long-lived refresh JWT (`REFRESH_TOKEN_EXPIRE_DAYS`)."""
    return _encode_token(user_id, REFRESH_TOKEN_TYPE, timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS))


def decode_jwt_token(
    token: str, *, expected_type: str | None = ACCESS_TOKEN_TYPE
) -> dict[str, Any]:
    """Verify signature and expiry, and return the claims.

    Raises `AuthenticationError` for expired, malformed, tampered or wrong-type tokens.
    Only access tokens are accepted by default. Pass `expected_type="refresh"` for refresh tokens.
    `None` skips the type check.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require_exp": True, "require_sub": True, "require_iat": True},
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired.", code="TOKEN_EXPIRED") from exc
    except JWTError as exc:
        raise AuthenticationError("Invalid token.", code="INVALID_TOKEN") from exc

    if expected_type is not None and claims.get("type") != expected_type:
        raise AuthenticationError("Wrong token type.", code="INVALID_TOKEN_TYPE")
    return claims


# --------------------------------------------------------------------------------------
# One-time codes (login OTP, number-change confirmation, ...)
# --------------------------------------------------------------------------------------
def generate_otp_code(length: int = 6) -> str:
    """Cryptographically random numeric code."""
    return "".join(secrets.choice(string.digits) for _ in range(length))


def hash_otp_code(code: str) -> str:
    """Keyed HMAC-SHA256 of the code, hex-encoded.

    Short numeric codes have tiny entropy, so a plain unsalted hash could be brute-forced from a leaked
    table in microseconds. Keying with the server secret prevents that. Rotating JWT_SECRET invalidates
    any outstanding codes, which is acceptable because they are short-lived.
    """
    key = get_settings().JWT_SECRET.encode("utf-8")
    return hmac.new(key, code.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_otp_code(code: str, code_hash: str) -> bool:
    """Constant-time check of `code` against a stored hash."""
    if not code or not code_hash:
        return False
    return hmac.compare_digest(hash_otp_code(code).encode("utf-8"), code_hash.encode("utf-8"))


# --------------------------------------------------------------------------------------
# Webhook / admin verification
# --------------------------------------------------------------------------------------
def verify_whatsapp_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Validate Meta's `X-Hub-Signature-256: sha256=<hexdigest>` header.

    `raw_body` MUST be the untouched request bytes (read via `await request.body()` before any JSON parsing).
    """
    if not signature_header or not app_secret:
        return False
    header = signature_header.strip()
    if not header.startswith(_WHATSAPP_SIGNATURE_PREFIX):
        return False
    received = header[len(_WHATSAPP_SIGNATURE_PREFIX):].strip().lower()
    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode("utf-8"), received.encode("utf-8"))


def verify_admin_api_key(api_key: str | None, expected_key: str) -> bool:
    """Constant-time comparison of the supplied admin key with the configured one."""
    if not api_key or not expected_key:
        return False
    return hmac.compare_digest(api_key.encode("utf-8"), expected_key.encode("utf-8"))