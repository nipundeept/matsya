# FILE:                  backend/app/core/dependencies.py
# PURPOSE:               Reusable FastAPI request dependencies for JWT user authentication, admin key checks, and low-bandwidth ETag/Cache-Control helpers.
# FEATURES:              Low-bandwidth caching (F7), Web JWT auth (F26), Admin auth
# TECH:                  FastAPI `Depends`, `HTTPBearer`, `APIKeyHeader`, `Request`, `Response`, `hashlib`.
# CONTENTS TO IMPLEMENT:
#   - `async def get_current_user(credentials, db) -> User` (raises 401 on invalid/expired JWT or inactive user)
#   - `async def get_optional_user(credentials, db) -> User | None`
#   - `async def require_admin_api_key(x_admin_api_key: str = Security(...)) -> None` (raises 403 if invalid)
#   - `def compute_etag(payload_bytes: bytes) -> str`
#   - `def check_etag_not_modified(request: Request, response: Response, etag: str, max_age_s: int) -> bool` (sets `ETag` and `Cache-Control` headers)
# INPUTS:                HTTP `Authorization: Bearer ...`, `X-Admin-API-Key`, `If-None-Match` headers, and async DB session.
# OUTPUTS:               Authenticated `User` ORM instance or HTTP 304/401/403 short-circuit.
# CONNECTS TO:           app/core/security.py, app/core/database.py, app/users/models.py, all domain `router.py` files.
# DATA NOTES:            Keep `ETag` quoted per RFC 7232 (`"..."`) so mobile browsers and CDNs match `If-None-Match` reliably.
# GOTCHAS:               In low-bandwidth routes (`F7`), ensure `ETag` reflects both `status_cache.last_updated` and user `lang` query param.
# TODO:                  1) Implement `get_current_user` and `get_optional_user` 2) Implement `require_admin_api_key` 3) Implement `compute_etag` and `Cache-Control` helper.
# FILE:                  backend/app/core/dependencies.py
# PURPOSE:               Reusable FastAPI request dependencies for JWT user authentication, admin key checks, and
#                        low-bandwidth ETag/Cache-Control helpers.
# FEATURES:              Low-bandwidth caching (F7), Web JWT auth (F26), Admin auth
# TECH:                  FastAPI `Depends`, `HTTPBearer`, `APIKeyHeader`, `Request`, `Response`, `hashlib`.
# CONNECTS TO:           app/core/config.py, app/core/database.py, app/core/security.py, app/core/exceptions.py,
#                        app/users/models.py, all domain `router.py` files.
#
# DATA NOTES:            ETags are quoted per RFC 7232 (`"..."`) so mobile browsers and CDNs match `If-None-Match`.
# GOTCHAS:               - Low-bandwidth routes (F7) must derive the ETag from BOTH `status_cache.last_updated` and the
#                          `lang` query param: use `build_status_etag(...)`.
#                        - Returning a fresh `Response(304)` does NOT inherit headers set on the injected `response`;
#                          use `not_modified_response(etag, max_age_s)`.
#                        - `main.py` must set `app.state.messaging` to a `MessagingProvider`.

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request, Response, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ExternalProviderError,
)
from app.core.protocols import MessagingProvider
from app.core.security import ACCESS_TOKEN_TYPE, decode_jwt_token, verify_admin_api_key
from app.users.models import User

__all__ = [
    "get_settings",
    "get_db",
    "DbSession",
    "AppSettings",
    "bearer_scheme",
    "admin_key_header",
    "get_current_user",
    "get_optional_user",
    "require_admin_api_key",
    "get_messaging",
    "compute_etag",
    "build_status_etag",
    "check_etag_not_modified",
    "not_modified_response",
]

# auto_error=False so a missing credential raises OUR AuthenticationError, giving the same JSON shape as every other error.
bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")
admin_key_header = APIKeyHeader(name="X-Admin-API-Key", auto_error=False)

# Convenient annotated aliases for router signatures.
DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


# --------------------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------------------
async def _load_user_from_credentials(
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AuthenticationError("Missing bearer token.", code="MISSING_TOKEN")

    claims = decode_jwt_token(credentials.credentials, expected_type=ACCESS_TOKEN_TYPE)
    try:
        user_id = UUID(str(claims["sub"]))
        issued_at = int(claims["iat"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AuthenticationError("Invalid token claims.", code="INVALID_TOKEN") from exc

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or inactive.", code="USER_INACTIVE")
    if not user.accepts_token_issued_at(issued_at):
        raise AuthenticationError("Token has been revoked.", code="TOKEN_REVOKED")
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticated user, or 401 for a missing/invalid/expired token or inactive account."""
    return await _load_user_from_credentials(credentials, db)


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """The authenticated user, or None for anonymous callers.

    An invalid or expired token is treated as anonymous rather than an error, so public endpoints stay
    usable for fishers whose app holds a stale token.
    """
    if credentials is None:
        return None
    try:
        return await _load_user_from_credentials(credentials, db)
    except AuthenticationError:
        return None


async def require_admin_api_key(
    x_admin_api_key: str | None = Security(admin_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    """Guard admin routes with `X-Admin-API-Key`; raises 403 when missing or wrong."""
    if not verify_admin_api_key(x_admin_api_key, settings.ADMIN_API_KEY):
        raise AuthorizationError("Invalid or missing admin API key.", code="ADMIN_KEY_INVALID")


# --------------------------------------------------------------------------------------
# Providers
# --------------------------------------------------------------------------------------
def get_messaging(request: Request) -> MessagingProvider:
    """The messaging client that main.py stored on `app.state.messaging`."""
    provider = getattr(request.app.state, "messaging", None)
    if provider is None:
        raise ExternalProviderError("Messaging is not configured.", http_status=503)
    return provider


# --------------------------------------------------------------------------------------
# Low-bandwidth ETag / Cache-Control helpers (F7)
# --------------------------------------------------------------------------------------
def compute_etag(payload_bytes: bytes) -> str:
    """Strong, quoted ETag (`"<32 hex chars>"`) from the response payload bytes."""
    return f'"{hashlib.sha256(payload_bytes).hexdigest()[:32]}"'


def build_status_etag(last_updated: datetime | None, lang: str, *extra: str) -> str:
    """ETag for status routes: changes when the cache refreshes OR the requested language changes."""
    stamp = last_updated.isoformat() if last_updated is not None else "none"
    parts = [stamp, lang, *extra]
    return compute_etag("|".join(parts).encode("utf-8"))


def _normalize_etag(value: str) -> str:
    """Drop the weak prefix; GET/HEAD conditional requests use weak comparison (RFC 7232 §2.3.2)."""
    value = value.strip()
    return value[2:] if value.startswith("W/") else value


def _if_none_match_hits(header_value: str | None, etag: str) -> bool:
    if not header_value:
        return False
    header_value = header_value.strip()
    if header_value == "*":
        return True
    target = _normalize_etag(etag)
    return any(_normalize_etag(candidate) == target for candidate in header_value.split(",") if candidate.strip())


def check_etag_not_modified(
    request: Request,
    response: Response,
    etag: str,
    max_age_s: int,
    *,
    public: bool = True,
) -> bool:
    """Set `ETag` and `Cache-Control` on `response`; return True if the client's copy is still fresh.

    When True, the route should short-circuit with `return not_modified_response(etag, max_age_s)`.
    Use `public=False` for per-user payloads so shared caches/CDNs do not store them.
    """
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = f"{'public' if public else 'private'}, max-age={max_age_s}"
    if request.method not in ("GET", "HEAD"):
        return False
    return _if_none_match_hits(request.headers.get("if-none-match"), etag)


def not_modified_response(etag: str, max_age_s: int, *, public: bool = True) -> Response:
    """Bodyless 304 carrying the validators a cache needs."""
    return Response(
        status_code=status.HTTP_304_NOT_MODIFIED,
        headers={
            "ETag": etag,
            "Cache-Control": f"{'public' if public else 'private'}, max-age={max_age_s}",
        },
    )