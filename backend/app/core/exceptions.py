# FILE:                  backend/app/core/exceptions.py
# PURPOSE:               Domain-specific exception hierarchy and FastAPI exception handlers returning structured, consistent JSON error payloads.
# FEATURES:              Platform error handling across F1-F26
# TECH:                  FastAPI `Request`, `JSONResponse`, `status`.
# CONTENTS TO IMPLEMENT:
#   - `class DomainError(Exception)`: base exception with `code`, `message`, `http_status`
#   - `NotFoundError`, `AuthenticationError`, `AuthorizationError`, `ValidationDomainError`, `ExternalProviderError`, `RateLimitError`, `CoolingOffError`
#   - `register_exception_handlers(app: FastAPI) -> None` mapping `DomainError` subclasses to clean JSON `{error: {code, message, details}}`
# INPUTS:                Exceptions raised by domain services.
# OUTPUTS:               Structured HTTP 4xx/5xx JSON responses without leaking stack traces or secrets.
# CONNECTS TO:           app/main.py, all domain `service.py` and `router.py` modules.
# DATA NOTES:            Safety-critical `NO_DATA` states are NOT errors—they are valid domain responses returned with HTTP 200 and `risk_level="NO_DATA"`.
# GOTCHAS:               Never swallow unexpected DB/security exceptions silently; log with correlation context while sanitizing client error output.
# TODO:                  1) Define `DomainError` hierarchy 2) Implement `register_exception_handlers(app)`.
# FILE:                  backend/app/core/exceptions.py
# PURPOSE:               Domain-specific exception hierarchy and FastAPI exception handlers returning structured, consistent JSON error payloads.
# FEATURES:              Platform error handling across F1-F26
# TECH:                  FastAPI `Request`, `JSONResponse`, `status`.
# CONNECTS TO:           app/main.py, all domain `service.py` and `router.py` modules, app/core/security.py, app/core/dependencies.py.
#
# DATA NOTES:            Safety-critical `NO_DATA` states are NOT errors. They are valid domain responses returned with
#                        HTTP 200 and `risk_level="NO_DATA"`, so never raise a DomainError for them.
# GOTCHAS:               Unexpected exceptions are logged with correlation context but the client only ever receives a
#                        generic message plus the request id. Stack traces and secrets never leave the server.

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

__all__ = [
    "DomainError",
    "NotFoundError",
    "AuthenticationError",
    "AuthorizationError",
    "ValidationDomainError",
    "ExternalProviderError",
    "RateLimitError",
    "CoolingOffError",
    "build_error_payload",
    "register_exception_handlers",
]

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


# --------------------------------------------------------------------------------------
# Exception hierarchy
# --------------------------------------------------------------------------------------
class DomainError(Exception):
    """Base class for all expected, client-facing domain errors.

    Subclasses set class-level defaults for `code`, `message` and `http_status`;
    any of them can be overridden per instance.
    """

    code: str = "DOMAIN_ERROR"
    message: str = "A domain error occurred."
    http_status: int = status.HTTP_400_BAD_REQUEST

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        http_status: int | None = None,
        details: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        if message is not None:
            self.message = message
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        self.details: dict[str, Any] = dict(details) if details else {}
        self.headers: dict[str, str] = dict(headers) if headers else {}
        super().__init__(self.message)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(code={self.code!r}, message={self.message!r}, "
            f"http_status={self.http_status})"
        )


class NotFoundError(DomainError):
    code = "NOT_FOUND"
    message = "The requested resource was not found."
    http_status = status.HTTP_404_NOT_FOUND


class AuthenticationError(DomainError):
    """Missing, invalid or expired credentials (HTTP 401)."""

    code = "AUTHENTICATION_FAILED"
    message = "Authentication failed."
    http_status = status.HTTP_401_UNAUTHORIZED

    def __init__(self, message: str | None = None, **kwargs: Any) -> None:
        headers = dict(kwargs.pop("headers", None) or {})
        headers.setdefault("WWW-Authenticate", "Bearer")
        super().__init__(message, headers=headers, **kwargs)


class AuthorizationError(DomainError):
    """Authenticated (or key-bearing) caller is not allowed to do this (HTTP 403)."""

    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."
    http_status = status.HTTP_403_FORBIDDEN


class ValidationDomainError(DomainError):
    """Business-rule validation failure (distinct from request-schema validation)."""

    code = "VALIDATION_ERROR"
    message = "The request is not valid."
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY


class ExternalProviderError(DomainError):
    """An upstream provider (WhatsApp, Sarvam AI, Copernicus, MOSDAC, OSRM, ...) failed."""

    code = "EXTERNAL_PROVIDER_ERROR"
    message = "An upstream provider failed to respond correctly."
    http_status = status.HTTP_502_BAD_GATEWAY

    def __init__(self, message: str | None = None, *, provider: str | None = None, **kwargs: Any) -> None:
        details = dict(kwargs.pop("details", None) or {})
        if provider:
            details.setdefault("provider", provider)
        super().__init__(message, details=details, **kwargs)
        self.provider = provider


class RateLimitError(DomainError):
    code = "RATE_LIMITED"
    message = "Too many requests. Please try again later."
    http_status = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, message: str | None = None, *, retry_after_s: int | None = None, **kwargs: Any) -> None:
        headers = dict(kwargs.pop("headers", None) or {})
        details = dict(kwargs.pop("details", None) or {})
        if retry_after_s is not None:
            headers.setdefault("Retry-After", str(int(retry_after_s)))
            details.setdefault("retry_after_s", int(retry_after_s))
        super().__init__(message, headers=headers, details=details, **kwargs)
        self.retry_after_s = retry_after_s


class CoolingOffError(DomainError):
    """A protected change (e.g. emergency-contact number) is still inside its cooling-off window."""

    code = "COOLING_OFF_ACTIVE"
    message = "This change is not allowed yet because a cooling-off period is active."
    http_status = status.HTTP_409_CONFLICT

    def __init__(self, message: str | None = None, *, available_at: datetime | None = None, **kwargs: Any) -> None:
        details = dict(kwargs.pop("details", None) or {})
        if available_at is not None:
            details.setdefault("available_at", available_at.isoformat())
        super().__init__(message, details=details, **kwargs)
        self.available_at = available_at


# --------------------------------------------------------------------------------------
# Payload helpers
# --------------------------------------------------------------------------------------
def build_error_payload(code: str, message: str, details: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return the canonical error body: `{"error": {"code", "message", "details"}}`."""
    return {"error": {"code": code, "message": message, "details": dict(details) if details else {}}}


def _request_id(request: Request) -> str:
    """Correlation id from the incoming header if well formed, or a fresh one."""
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    return supplied if _REQUEST_ID_PATTERN.fullmatch(supplied) else uuid.uuid4().hex


_HTTP_STATUS_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "AUTHENTICATION_FAILED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


# --------------------------------------------------------------------------------------
# Handlers
# --------------------------------------------------------------------------------------
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    log_extra = {
        "request_id": _request_id(request),
        "method": request.method,
        "path": request.url.path,
        "code": exc.code,
    }
    if exc.http_status >= 500:
        logger.warning("Domain error %s: %s", exc.code, exc.message, extra=log_extra)
    else:
        logger.info("Domain error %s: %s", exc.code, exc.message, extra=log_extra)
    return JSONResponse(
        status_code=exc.http_status,
        content=build_error_payload(exc.code, exc.message, jsonable_encoder(exc.details)),
        headers=exc.headers or None,
    )


async def request_validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Only location/message/type are returned. The offending input value is deliberately dropped
    # because it may contain secrets (passwords, OTPs, tokens).
    errors = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "message": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=build_error_payload("REQUEST_VALIDATION_ERROR", "Request validation failed.", {"errors": errors}),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    details: dict[str, Any] = {}
    if isinstance(exc.detail, str):
        message = exc.detail
    else:
        message = "Request failed."
        details = {"detail": jsonable_encoder(exc.detail)}
    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_payload(code, message, details),
        headers=dict(exc.headers) if exc.headers else None,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = _request_id(request)
    logger.exception(
        "Unhandled exception on %s %s (request_id=%s)",
        request.method,
        request.url.path,
        request_id,
        extra={"request_id": request_id, "method": request.method, "path": request.url.path},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=build_error_payload(
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
            {"request_id": request_id},
        ),
        headers={REQUEST_ID_HEADER: request_id},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all handlers so every error leaves the API as `{error: {code, message, details}}`."""
    app.add_exception_handler(DomainError, domain_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)