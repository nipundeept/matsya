# FILE:                  backend/app/users/router.py
# PURPOSE:               FastAPI `/api/v1/auth/*` and `/api/v1/users/*` router for WhatsApp web login, JWT refresh/logout, profile management, and emergency contacts CRUD.
# FEATURES:              Emergency contacts (F18), Account changes (F25), Website login via WhatsApp (F26)
# TECH:                  FastAPI `APIRouter(prefix="/api/v1")`, JWT `get_current_user`, CORS via `CORS_ORIGINS`.
# CONTENTS TO IMPLEMENT:
#   - `POST /api/v1/auth/whatsapp/start` -> `WebLoginStartOut` (public)
#   - `GET /api/v1/auth/whatsapp/status/{login_id}` -> `WebLoginStatusOut` (public polling)
#   - `POST /api/v1/auth/refresh` -> `TokenPairOut` (valid refresh token)
#   - `POST /api/v1/auth/logout` -> `204 No Content` (Auth: JWT)
#   - `GET /api/v1/users/me` -> `UserProfileOut` (Auth: JWT)
#   - `PATCH /api/v1/users/me` -> `UserProfileOut` (Auth: JWT)
#   - `GET /api/v1/users/me/contacts` -> `list[EmergencyContactOut]` (Auth: JWT)
#   - `POST /api/v1/users/me/contacts` -> `EmergencyContactOut` (Auth: JWT, triggers opt-in message)
#   - `DELETE /api/v1/users/me/contacts/{contact_id}` -> `204 No Content` (Auth: JWT)
# INPUTS:                HTTP requests, JWT bearer tokens, login polling IDs, contact CRUD payloads.
# OUTPUTS:               JSON auth tokens, user profiles, and emergency contact lists.
# CONNECTS TO:           app/users/service.py, app/users/schemas.py, app/core/dependencies.py, app/main.py.
# DATA NOTES:            Phone number changes are security-sensitive and handled through the WhatsApp two-sided flow (F25).
# GOTCHAS:               Rate-limit `/auth/whatsapp/start` and `/auth/whatsapp/status/{login_id}` polling to prevent code brute-forcing.
# TODO:                  1) Register all 9 `/api/v1/auth/*` and `/api/v1/users/*` endpoints.

"""Authentication, profile and emergency contact endpoints.

ASSUMED INTERFACES (check these against the real files):
  core/dependencies.py
    get_db            yields an AsyncSession (expire_on_commit=False)
    get_current_user  returns the User for a valid, unrevoked ACCESS token
    get_messaging     returns a MessagingProvider
  core/security.py
    decode_jwt_token(token, expected_type=...) -> claims; raises
                      AuthenticationError
    create_access_token(user_id), create_refresh_token(user_id)

CORS is configured on the app in main.py, not here.
"""

import time
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user, get_db, get_messaging
from app.core.exceptions import AuthenticationError, RateLimitError
from app.core.protocols import MessagingProvider
from app.core.security import (
    REFRESH_TOKEN_TYPE,
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
)
from app.users.models import EmergencyContact, User
from app.users.schemas import (
    DevWhatsappVerifyIn,
    DevWhatsappVerifyOut,
    EmergencyContactCreateIn,
    EmergencyContactOut,
    RefreshTokenIn,
    TokenPairOut,
    UserProfileOut,
    UserProfileUpdateIn,
    WebLoginStartIn,
    WebLoginStartOut,
    WebLoginStatusOut,
)
from app.users.service import UserService, UserServiceError

router = APIRouter(prefix="/api/v1")
service = UserService()

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Messaging = Annotated[MessagingProvider, Depends(get_messaging)]


# --- Rate limiting ----------------------------------------------------------


class RateLimiter:
    """Sliding window limit held in memory.

    Each server process counts separately and a restart resets the counts.
    Use a shared store (such as Redis) or a gateway limit in production.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._next_cleanup = 0.0

    def check(self, key: str) -> None:
        now = time.monotonic()
        if now >= self._next_cleanup:
            # Drop idle keys so memory does not grow without limit.
            self._hits = {
                k: v for k, v in self._hits.items() if v[-1] > now - self.window
            }
            self._next_cleanup = now + self.window

        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            retry_after = int(hits[0] + self.window - now) + 1
            raise RateLimitError(retry_after_s=retry_after)
        hits.append(now)


def limit_by_ip(limiter: RateLimiter) -> Callable[[Request], Awaitable[None]]:
    # Behind a proxy, configure trusted proxy headers or all users share one IP.
    async def dependency(request: Request) -> None:
        settings = get_settings()
        if settings.DEBUG or settings.APP_ENV.lower() in ("dev", "development", "local"):
            return
        limiter.check(request.client.host if request.client else "unknown")

    return dependency


# Starting values: many users on one mobile network may share an IP address.
start_limit = limit_by_ip(RateLimiter(limit=60, window_seconds=60))
status_limit = limit_by_ip(RateLimiter(limit=240, window_seconds=60))
refresh_limit = limit_by_ip(RateLimiter(limit=60, window_seconds=60))
# Per user: each new contact can send a WhatsApp message.
contact_limiter = RateLimiter(limit=20, window_seconds=3600)


def _no_store(response: Response) -> None:
    """Stop browsers and proxies caching codes and tokens."""
    response.headers["Cache-Control"] = "no-store"


# --- Authentication ---------------------------------------------------------


@router.post(
    "/auth/whatsapp/start",
    response_model=WebLoginStartOut,
    dependencies=[Depends(start_limit), Depends(_no_store)],
    tags=["auth"],
)
async def start_login(
    db: DbSession,
    body: WebLoginStartIn | None = Body(default=None),
    phone_number: str | None = None,
) -> WebLoginStartOut:
    target_phone = (body.phone if body and body.phone else None) or phone_number
    return await service.start_whatsapp_web_login(db, phone_number=target_phone)


@router.get(
    "/auth/whatsapp/status/{login_id}",
    response_model=WebLoginStatusOut,
    dependencies=[Depends(status_limit), Depends(_no_store)],
    tags=["auth"],
)
async def login_status(login_id: UUID, db: DbSession) -> WebLoginStatusOut:
    return await service.poll_whatsapp_web_login(db, login_id)


@router.post(
    "/auth/whatsapp/dev-verify",
    response_model=DevWhatsappVerifyOut,
    dependencies=[Depends(start_limit), Depends(_no_store)],
    tags=["auth"],
)
async def dev_verify_login(
    body: DevWhatsappVerifyIn, db: DbSession
) -> DevWhatsappVerifyOut:
    """Local dev helper verifying a login code in Postgres and returning JWT tokens directly."""
    tokens = await service.dev_verify_and_issue_tokens(db, body.phone_number, body.code)
    if tokens is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired login code.")
    return DevWhatsappVerifyOut(
        verified=True,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type="bearer",
    )


@router.post(
    "/auth/refresh",
    response_model=TokenPairOut,
    dependencies=[Depends(refresh_limit), Depends(_no_store)],
    tags=["auth"],
)
async def refresh_tokens(body: RefreshTokenIn, db: DbSession) -> TokenPairOut:
    invalid = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid refresh token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = decode_jwt_token(
            body.refresh_token, expected_type=REFRESH_TOKEN_TYPE
        )
        user_id = UUID(claims["sub"])
        issued_at = int(claims["iat"])
    except (AuthenticationError, KeyError, TypeError, ValueError):
        raise invalid from None

    user = await db.get(User, user_id)
    if (
        user is None
        or not user.is_active
        or not user.accepts_token_issued_at(issued_at)
    ):
        raise invalid
    # The old refresh token stays valid until it expires or the user logs out.
    return TokenPairOut(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post(
    "/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"]
)
async def logout(user: CurrentUser, db: DbSession) -> None:
    """Sign out on ALL devices by rejecting every token issued so far."""
    user.tokens_valid_after = datetime.now(UTC)
    await db.commit()


# --- Profile ----------------------------------------------------------------


@router.get(
    "/users/me",
    response_model=UserProfileOut,
    dependencies=[Depends(_no_store)],
    tags=["users"],
)
async def get_profile(user: CurrentUser) -> User:
    return user


@router.patch("/users/me", response_model=UserProfileOut, tags=["users"])
async def update_profile(
    body: UserProfileUpdateIn, user: CurrentUser, db: DbSession
) -> UserProfileOut:
    try:
        return await service.update_profile(db, user, body)
    except UserServiceError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


# --- Emergency contacts -----------------------------------------------------


@router.get(
    "/users/me/contacts",
    response_model=list[EmergencyContactOut],
    dependencies=[Depends(_no_store)],
    tags=["contacts"],
)
async def list_contacts(user: CurrentUser, db: DbSession) -> list[EmergencyContact]:
    result = await db.scalars(
        select(EmergencyContact)
        .where(EmergencyContact.user_id == user.id)
        .order_by(EmergencyContact.created_at)
    )
    return list(result)


@router.post(
    "/users/me/contacts",
    response_model=EmergencyContactOut,
    status_code=status.HTTP_201_CREATED,
    tags=["contacts"],
)
async def add_contact(
    body: EmergencyContactCreateIn,
    user: CurrentUser,
    db: DbSession,
    messaging: Messaging,
) -> EmergencyContactOut:
    contact_limiter.check(str(user.id))
    try:
        return await service.add_emergency_contact(db, user, body, messaging)
    except UserServiceError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.delete(
    "/users/me/contacts/{contact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["contacts"],
)
async def delete_contact(contact_id: UUID, user: CurrentUser, db: DbSession) -> None:
    try:
        await service.remove_emergency_contact(db, user.id, contact_id)
    except UserServiceError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc