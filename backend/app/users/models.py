# FILE:                  backend/app/users/models.py
# PURPOSE:               SQLAlchemy 2.0 async ORM models for users, opt-in emergency contacts, two-sided phone number change requests, and WhatsApp web login codes.
# FEATURES:              Emergency contacts (F18), WhatsApp sign-up (F22), Account changes (F25), Website login via WhatsApp (F26)
# TECH:                  SQLAlchemy 2.0, PostgreSQL `UUID`, `TIMESTAMPTZ`.
# CONTENTS TO IMPLEMENT:
#   - `User` (`users`): `id` UUID PK, `phone_number` str unique (E.164), `display_name` str|None, `fisher_id_code` str|None,
#     `language` str (`kn`/`en`/`hi`), `home_site_id` nullable FK(`landing_sites.id`), `consent_phone_at` TIMESTAMPTZ|None, `consent_location_at` TIMESTAMPTZ|None, `is_active` bool, `created_at`, `updated_at`
#   - `EmergencyContact` (`emergency_contacts`): `id` UUID PK, `user_id` FK(`users.id`), `name` str, `phone_number` str,
#     `opt_in_status` str (`PENDING`/`ACTIVE`/`DECLINED`/`REVOKED`), `opt_in_requested_at` TIMESTAMPTZ, `opted_in_at` TIMESTAMPTZ|None, `created_at`
#   - `NumberChangeRequest` (`number_change_requests`): `id` UUID PK, `user_id` FK(`users.id`), `old_phone` str, `new_phone` str,
#     `old_code_hash` str, `new_code_hash` str, `old_confirmed_at` TIMESTAMPTZ|None, `new_confirmed_at` TIMESTAMPTZ|None,
#     `cooling_off_until` TIMESTAMPTZ|None, `status` str (`PENDING`/`COOLING_OFF`/`COMPLETED`/`CANCELLED`/`EXPIRED`), `expires_at` TIMESTAMPTZ
#   - `WebsiteLoginCode` (`website_login_codes`): `id` UUID PK, `code_hash` str unique, `user_id` nullable FK(`users.id`),
#     `phone_number` str|None, `status` str (`PENDING`/`VERIFIED`/`EXPIRED`/`CONSUMED`), `expires_at` TIMESTAMPTZ, `verified_at` TIMESTAMPTZ|None
# INPUTS:                Imported by `alembic/env.py`, `core/dependencies.py`, `users/service.py`, and `whatsapp/flows_*.py`.
# OUTPUTS:               ORM models for user accounts, contact opt-in state, and secure auth/number-change state.
# CONNECTS TO:           app/core/database.py, app/advisory/models.py (`landing_sites`), app/safety/*.py, app/whatsapp/*.py.
# DATA NOTES:            Normalize all phone numbers to strict E.164 format (e.g., `+91...`) prior to persistence or lookup.
# GOTCHAS:               `emergency_contacts` must NEVER default to `ACTIVE` on creation—always start as `PENDING` until the contact replies `YES`.
# TODO:                  1) Define all 4 SQLAlchemy 2.0 ORM classes with indexes and unique constraints.

from __future__ import annotations

import re
import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

# ASSUMPTION: `Base` is the SQLAlchemy 2.0 DeclarativeBase defined in app/core/database.py.
from app.core.database import Base

__all__ = [
    "Language",
    "OptInStatus",
    "NumberChangeStatus",
    "LoginCodeStatus",
    "normalize_e164",
    "User",
    "EmergencyContact",
    "NumberChangeRequest",
    "WebsiteLoginCode",
]


# --------------------------------------------------------------------------- #
# Status values (stored as plain strings; allowed values enforced by CHECKs)
# --------------------------------------------------------------------------- #
class Language(StrEnum):
    KANNADA = "kn"
    ENGLISH = "en"
    HINDI = "hi"


class OptInStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    DECLINED = "DECLINED"
    REVOKED = "REVOKED"


class NumberChangeStatus(StrEnum):
    PENDING = "PENDING"
    COOLING_OFF = "COOLING_OFF"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class LoginCodeStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    EXPIRED = "EXPIRED"
    CONSUMED = "CONSUMED"


def _in(column: str, enum_cls: type[StrEnum]) -> str:
    """Build a SQL `column IN ('A', 'B', ...)` expression from a StrEnum."""
    return f"{column} IN ({', '.join(repr(m.value) for m in enum_cls)})"


# --------------------------------------------------------------------------- #
# Phone number helpers
# --------------------------------------------------------------------------- #
_E164_PATTERN = r"^\+[1-9][0-9]{7,14}$"  # same pattern is used in the DB CHECK constraints
_E164_RE = re.compile(_E164_PATTERN)


def normalize_e164(raw: str) -> str:
    """Return `raw` as strict E.164 (for example '+919876543210') or raise ValueError.

    Accepted inputs: '+91 98765 43210', '0091-98765-43210', and digit-only strings that
    already include the country code (WhatsApp `wa_id` values look like '919876543210').
    A bare 10-digit number is rejected on purpose, because guessing the country code
    could attach a user (or an SOS contact) to the wrong person.
    """
    if raw is None:
        raise ValueError("phone number is required")
    cleaned = re.sub(r"[\s\-().]", "", str(raw).strip())
    if not cleaned.startswith("+"):
        if cleaned.startswith("00"):
            cleaned = "+" + cleaned[2:]
        elif cleaned.isdigit() and 11 <= len(cleaned) <= 15:
            cleaned = "+" + cleaned
        else:
            raise ValueError("phone number must include the country code (E.164, e.g. +91...)")
    if not _E164_RE.fullmatch(cleaned):
        raise ValueError("phone number is not valid E.164")
    return cleaned


def _mask(phone: str | None) -> str:
    """Mask a phone number for logs and repr(), so full numbers never leak into logs."""
    if not phone:
        return "None"
    return phone[:3] + "*" * max(len(phone) - 5, 0) + phone[-2:]


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _tz() -> DateTime:
    return DateTime(timezone=True)


# --------------------------------------------------------------------------- #
# users
# --------------------------------------------------------------------------- #
class User(Base):
    """A fisherman account. The WhatsApp number is the identity (F22)."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("phone_number", name="uq_users_phone_number"),
        CheckConstraint(f"phone_number ~ '{_E164_PATTERN}'", name="phone_e164"),
        CheckConstraint(_in("language", Language), name="language"),
        # Unique when set; PostgreSQL allows many NULLs in a unique index.
        Index("uq_users_fisher_id_code", "fisher_id_code", unique=True),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    phone_number: Mapped[str] = mapped_column(String(16), nullable=False)  # E.164
    display_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fisher_id_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    language: Mapped[str] = mapped_column(
        String(2), nullable=False, default=Language.KANNADA.value, server_default=Language.KANNADA.value
    )
    home_site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    consent_phone_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    consent_location_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    # Tokens issued up to this time are rejected (logout, number change).
    tokens_valid_after: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(_tz(), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        _tz(), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    # selectin avoids lazy-load errors in async sessions.
    contacts: Mapped[list[EmergencyContact]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )

    @validates("phone_number")
    def _validate_phone(self, _key: str, value: str) -> str:
        return normalize_e164(value)

    def accepts_token_issued_at(self, issued_at: int) -> bool:
        """`issued_at` is the token's `iat` claim, in Unix seconds."""
        if self.tokens_valid_after is None:
            return True
        return issued_at > int(self.tokens_valid_after.timestamp())

    def __repr__(self) -> str:
        return f"<User id={self.id} phone={_mask(self.phone_number)} lang={self.language}>"


# --------------------------------------------------------------------------- #
# emergency_contacts
# --------------------------------------------------------------------------- #
class EmergencyContact(Base):
    """A family contact who receives SOS and overdue-trip messages.

    Starts as PENDING and becomes ACTIVE only when the contact replies YES (F18).
    """

    __tablename__ = "emergency_contacts"
    __table_args__ = (
        UniqueConstraint("user_id", "phone_number", name="uq_emergency_contacts_user_phone"),
        CheckConstraint(f"phone_number ~ '{_E164_PATTERN}'", name="phone_e164"),
        CheckConstraint(_in("opt_in_status", OptInStatus), name="opt_in_status"),
        # An ACTIVE contact must have a recorded opt-in time, so nobody is ACTIVE without consent.
        CheckConstraint(
            "opt_in_status <> 'ACTIVE' OR opted_in_at IS NOT NULL",
            name="active_has_opt_in_time",
        ),
        # Used to find pending contacts when a YES / NO reply arrives from their number.
        Index("ix_emergency_contacts_phone_status", "phone_number", "opt_in_status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(16), nullable=False)  # E.164
    # Never default to ACTIVE: every contact starts PENDING.
    opt_in_status: Mapped[str] = mapped_column(
        String(10), nullable=False, default=OptInStatus.PENDING.value, server_default=OptInStatus.PENDING.value
    )
    # Empty until the opt-in message has actually been sent.
    opt_in_requested_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    opted_in_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(_tz(), nullable=False, server_default=func.now())

    user: Mapped[User] = relationship(back_populates="contacts")

    @validates("phone_number")
    def _validate_phone(self, _key: str, value: str) -> str:
        return normalize_e164(value)

    def __repr__(self) -> str:
        return f"<EmergencyContact id={self.id} phone={_mask(self.phone_number)} status={self.opt_in_status}>"


# --------------------------------------------------------------------------- #
# number_change_requests
# --------------------------------------------------------------------------- #
class NumberChangeRequest(Base):
    """Two-sided phone number change (F25): both the old and new number must confirm,
    then a cooling-off period runs and the old number is notified before it completes.
    Codes are stored only as hashes (hash them with core/security.py)."""

    __tablename__ = "number_change_requests"
    __table_args__ = (
        CheckConstraint(f"old_phone ~ '{_E164_PATTERN}'", name="old_phone_e164"),
        CheckConstraint(f"new_phone ~ '{_E164_PATTERN}'", name="new_phone_e164"),
        CheckConstraint("old_phone <> new_phone", name="phones_differ"),
        CheckConstraint(_in("status", NumberChangeStatus), name="status"),
        CheckConstraint(
            "status <> 'COOLING_OFF' OR cooling_off_until IS NOT NULL",
            name="cooling_off_has_end",
        ),
        # Only one open request per user at a time.
        Index(
            "uq_number_change_one_open_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'COOLING_OFF')"),
        ),
        Index("ix_number_change_new_phone", "new_phone"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    old_phone: Mapped[str] = mapped_column(String(16), nullable=False)
    new_phone: Mapped[str] = mapped_column(String(16), nullable=False)
    old_code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    new_code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    old_confirmed_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    new_confirmed_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    cooling_off_until: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)
    status: Mapped[str] = mapped_column(
        String(12),
        nullable=False,
        default=NumberChangeStatus.PENDING.value,
        server_default=NumberChangeStatus.PENDING.value,
    )
    expires_at: Mapped[datetime] = mapped_column(_tz(), nullable=False)
    # Wrong code entries; the service cancels the request at its limit.
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )

    @validates("old_phone", "new_phone")
    def _validate_phone(self, _key: str, value: str) -> str:
        return normalize_e164(value)

    def __repr__(self) -> str:
        return (
            f"<NumberChangeRequest id={self.id} old={_mask(self.old_phone)} "
            f"new={_mask(self.new_phone)} status={self.status}>"
        )


# --------------------------------------------------------------------------- #
# website_login_codes
# --------------------------------------------------------------------------- #
class WebsiteLoginCode(Base):
    """One-time code for 'Login with WhatsApp' (F26). The website shows a prefilled
    WhatsApp link; when the bot receives the code, the row becomes VERIFIED and the
    website session can be issued. Only a hash of the code is stored."""

    __tablename__ = "website_login_codes"
    __table_args__ = (
        UniqueConstraint("code_hash", name="uq_website_login_codes_code_hash"),
        CheckConstraint(
            f"phone_number IS NULL OR phone_number ~ '{_E164_PATTERN}'",
            name="phone_e164",
        ),
        CheckConstraint(_in("status", LoginCodeStatus), name="status"),
        CheckConstraint(
            "status NOT IN ('VERIFIED', 'CONSUMED') OR verified_at IS NOT NULL",
            name="verified_has_time",
        ),
        # Supports the cleanup job that expires old codes.
        Index("ix_website_login_codes_status_expires", "status", "expires_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    phone_number: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default=LoginCodeStatus.PENDING.value,
        server_default=LoginCodeStatus.PENDING.value,
    )
    expires_at: Mapped[datetime] = mapped_column(_tz(), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(_tz(), nullable=True)

    @validates("phone_number")
    def _validate_phone(self, _key: str, value: str | None) -> str | None:
        return None if value is None else normalize_e164(value)

    def __repr__(self) -> str:
        return f"<WebsiteLoginCode id={self.id} status={self.status} phone={_mask(self.phone_number)}>"