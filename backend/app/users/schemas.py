# FILE:                  backend/app/users/schemas.py
# PURPOSE:               Pydantic v2 schemas for user profile, emergency contact opt-in CRUD, WhatsApp web login start/polling, and JWT token responses.
# FEATURES:              Emergency contacts (F18), Account changes (F25), Website login via WhatsApp (F26)
# TECH:                  Pydantic v2 (`BaseModel`, `UUID`, `datetime`).
# CONTENTS TO IMPLEMENT:
#   - `WebLoginStartOut`: `login_id: UUID`, `code: str`, `whatsapp_deep_link: str`, `expires_at: datetime`
#   - `WebLoginStatusOut`: `status: Literal["PENDING", "VERIFIED", "EXPIRED"]`, `access_token: str | None`, `refresh_token: str | None`, `token_type: str = "bearer"`
#   - `RefreshTokenIn` / `TokenPairOut`: `refresh_token`, `access_token`
#   - `UserProfileOut`: `id`, `phone_number`, `display_name`, `fisher_id_code`, `language`, `home_site_id`, `consent_phone_at`, `consent_location_at`
#   - `UserProfileUpdateIn`: optional `display_name`, `fisher_id_code`, `language`, `home_site_id`
#   - `EmergencyContactCreateIn`: `name: str`, `phone_number: str`
#   - `EmergencyContactOut`: `id`, `name`, `phone_number`, `opt_in_status`, `opt_in_requested_at`, `opted_in_at`
# INPUTS:                HTTP payloads from Web App and service responses.
# OUTPUTS:               Validated user, contact, and JWT auth DTOs.
# CONNECTS TO:           app/users/router.py, app/users/service.py.
# DATA NOTES:            Mask or validate E.164 phone numbers cleanly in Pydantic validators.
# GOTCHAS:               `WebLoginStatusOut` only returns JWT tokens once `status == "VERIFIED"` and transitions the login code to `CONSUMED` so it cannot be replayed.
# TODO:                  1) Define auth, profile, and emergency contact Pydantic schemas.

"""Request and response schemas for the users module."""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

# E.164: "+", a non-zero first digit, at most 15 digits in total.
_E164_PATTERN = re.compile(r"\+[1-9][0-9]{7,14}")
_PHONE_SEPARATORS = re.compile(r"[\s\-().]")


def normalize_phone_number(value: str) -> str:
    """Remove common separators and require E.164 format.

    The country code is never guessed: a wrong guess could send an SOS
    message to a stranger.
    """
    cleaned = _PHONE_SEPARATORS.sub("", value)
    if not _E164_PATTERN.fullmatch(cleaned):
        raise ValueError(
            "Phone number must include '+' and the country code (E.164 format)."
        )
    return cleaned


def mask_phone_number(value: str) -> str:
    """Hide all but the last four characters, for logs and non-owner views."""
    if len(value) <= 4:
        return "*" * len(value)
    return "*" * (len(value) - 4) + value[-4:]


PhoneNumber = Annotated[str, AfterValidator(normalize_phone_number)]
DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
FisherIdCode = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
]
# Must match `Language` in users/models.py.
LanguageCode = Annotated[
    Literal["kn", "en", "hi"],
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
]


class _InputModel(BaseModel):
    """Base for client payloads: reject unknown fields, keep input out of errors."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _OutputModel(BaseModel):
    """Base for responses: can be built directly from ORM objects."""

    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


# --- Authentication ---------------------------------------------------------


class WebLoginStartIn(_InputModel):
    phone: str | None = None


class WebLoginStartOut(_OutputModel):
    login_id: UUID
    code: str
    whatsapp_deep_link: str
    expires_at: datetime
    otp_sent: bool = False


class WebLoginStatusOut(_OutputModel):
    """Polling result for a WhatsApp web login.

    The service must atomically mark the login code CONSUMED when it issues
    tokens. This schema cannot prevent replay by itself.
    """

    status: Literal["PENDING", "VERIFIED", "EXPIRED"]
    access_token: str | None = Field(default=None, repr=False)
    refresh_token: str | None = Field(default=None, repr=False)
    token_type: str = "bearer"

    @model_validator(mode="after")
    def _tokens_match_status(self) -> "WebLoginStatusOut":
        if self.status == "VERIFIED":
            if not self.access_token or not self.refresh_token:
                raise ValueError("A VERIFIED login requires both tokens.")
        elif self.access_token is not None or self.refresh_token is not None:
            raise ValueError("Tokens are only allowed when status is VERIFIED.")
        return self


class DevWhatsappVerifyIn(_InputModel):
    code: str = Field(min_length=4, max_length=32)
    phone_number: PhoneNumber = "+919800000001"


class DevWhatsappVerifyOut(_OutputModel):
    verified: bool = True
    access_token: str | None = Field(default=None, repr=False)
    refresh_token: str | None = Field(default=None, repr=False)
    token_type: str = "bearer"


class RefreshTokenIn(_InputModel):
    refresh_token: str = Field(min_length=1, repr=False)


class TokenPairOut(_OutputModel):
    access_token: str = Field(min_length=1, repr=False)
    refresh_token: str = Field(min_length=1, repr=False)
    token_type: str = "bearer"


# --- Profile ----------------------------------------------------------------


class UserProfileOut(_OutputModel):
    id: UUID
    phone_number: str
    display_name: str | None = None
    fisher_id_code: str | None = None
    language: str
    home_site_id: UUID | None = None
    consent_phone_at: datetime | None = None
    consent_location_at: datetime | None = None


class UserProfileUpdateIn(_InputModel):
    """Partial update. Apply with `model_dump(exclude_unset=True)`.

    An omitted field is left unchanged. An explicit null clears the field,
    except for `language`, which cannot be cleared.
    """

    display_name: DisplayName | None = None
    fisher_id_code: FisherIdCode | None = None
    language: LanguageCode | None = None
    home_site_id: UUID | None = None

    @field_validator("language", mode="before")
    @classmethod
    def _language_not_null(cls, value: object) -> object:
        # Runs only when the client sends the field, not for the default.
        if value is None:
            raise ValueError("language cannot be null.")
        return value


# --- Emergency contacts -----------------------------------------------------


class EmergencyContactCreateIn(_InputModel):
    name: DisplayName
    phone_number: PhoneNumber


class EmergencyContactOut(_OutputModel):
    id: UUID
    name: str
    phone_number: str
    opt_in_status: Literal["PENDING", "ACTIVE", "DECLINED", "REVOKED"]
    opt_in_requested_at: datetime | None = None
    opted_in_at: datetime | None = None